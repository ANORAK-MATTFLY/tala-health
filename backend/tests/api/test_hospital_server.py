"""The hospital server with its PostgreSQL, and a computer that checks its logins there: both real, over HTTPS."""
import contextlib
import os
import re
import signal
import socket
import subprocess
import sys
import time

import pytest
from django.core.cache import cache
from django.test import Client

from tala.accounts import service
from tala.accounts.models import Account, Role, Session
from tala.hospital_link import connection, versions
from tala.hospital_link import service as hospital_link
from tala.hospital_server import backup, database
from tala.hospital_server.identity import create_certificate, server_code
from tala.shared.server_code import normalise, readable
from tests.api.test_central import PUBLIC_KEY, licence

PIN = "4826"
PROGRAM = [sys.executable, "-m", "tala.hospital_server.main"]
# All these tests sign in from one address, which the server would stop after 10 logins in a minute.
WITHOUT_LIMIT = [sys.executable, "-c", """
from tala.hospital_server import main
use_django = main.use_django
def without_limit(*args):
    use_django(*args)
    from tala.api.authentication import LoginThrottle
    LoginThrottle.rate = "10000/min"
main.use_django = without_limit
main.main()
"""]


class Server:
    def __init__(self, folder):
        self.folder = folder
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.address = f"127.0.0.1:{self.port}"
        self.process = None

    def start(self):
        self.process = subprocess.Popen([*WITHOUT_LIMIT, "run", "--data-dir", str(self.folder), "--port",
                                         str(self.port)], env={**os.environ, "TALA_LICENCE_PUBLIC_KEY": PUBLIC_KEY})
        deadline = time.time() + 60
        while True:
            with contextlib.suppress(OSError):
                socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
                return
            assert self.process.poll() is None and time.time() < deadline, (self.folder / "server.log").read_text()
            time.sleep(0.1)

    def stop(self):
        self.process.send_signal(signal.SIGTERM)
        self.process.wait(timeout=60)

    def menu(self, *answers):
        """What the administrator's menu shows."""
        try:
            done = subprocess.run([*PROGRAM, "--data-dir", str(self.folder), "--port", str(self.port)],
                                  input="\n".join([*answers, "0", ""]), capture_output=True, text=True,
                                  encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
        except subprocess.TimeoutExpired:
            server_log = self.folder / "server.log"
            alive = "running" if self.process and self.process.poll() is None else "stopped"
            pytest.fail(f"The menu waited 60 s; the server is {alive}. Its log:\n"
                        f"{server_log.read_text(errors='replace')[-6000:] if server_log.exists() else '(none)'}")
        assert done.returncode == 0, done.stdout + done.stderr
        return done.stdout


def create(name, role):
    return "2", name, PIN, PIN, role


DOCTOR, ADMINISTRATOR = "1", "2"


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    server = Server(tmp_path_factory.mktemp("hospital-server"))
    server.start()
    try:
        server.menu(*create("Chef", ADMINISTRATOR), *create("Dr Espérance Mbuyi", DOCTOR))
        yield server
    finally:
        server.stop()


@pytest.fixture
def computer(server, db, settings_override, monkeypatch):
    cache.clear()  # the login limit counts there
    # Each test's database numbers its sessions from 1 again.
    monkeypatch.setattr(hospital_link, "logins", hospital_link.Logins())
    settings_override(HOSPITAL_SERVER=server.address, STANDALONE=True,
                      HOSPITAL_SERVER_CODE=server_code(server.folder))
    return Client(headers={"host": "127.0.0.1"})


@pytest.fixture
def cut_off(settings_override):
    return lambda: settings_override(HOSPITAL_SERVER="127.0.0.1:1")


def login(client, name="dr esperance mbuyi", pin=PIN):
    return client.post("/api/auth/login", {"name": name, "password": pin}, "application/json")


def signed_in(client, *args):
    return {"authorization": f"Bearer {login(client, *args).json()['token']}"}


def test_the_hospital_server_checks_logins(computer):
    res = login(computer)
    assert res.status_code == 200
    assert res.json()["account"] == {"name": "Dr Espérance Mbuyi", "role": "doctor"}
    assert Session.find(res.json()["token"]).account.name == "Dr Espérance Mbuyi"
    assert login(computer, pin="0000").status_code == 401
    assert login(computer, name="Inconnu").status_code == 401
    assert Account.objects.count() == 1


def test_known_accounts_can_sign_in_while_the_server_is_unreachable(computer, server, cut_off, settings_override):
    assert "warning" not in login(computer).json()["account"]
    cut_off()
    offline = login(computer)
    assert offline.status_code == 200
    assert "vous travaillez sans lui" in offline.json()["account"]["warning"]
    settings_override(HOSPITAL_SERVER=server.address)  # it answers again
    assert "warning" not in login(computer).json()["account"]
    cut_off()
    assert login(computer, pin="0000").status_code == 401
    unknown = login(computer, name="Inconnu")
    assert unknown.status_code == 503
    assert "ne répond pas" in unknown.json()["detail"]["message"]


def test_a_pin_changed_or_an_account_closed_on_the_server_stops_working_here(computer, cut_off):
    old = service.create("Dr Espérance Mbuyi", "1111", Role.DOCTOR, by="test")  # what this computer remembers
    token = Session.open(old)
    assert login(computer, pin="1111").status_code == 401
    assert Session.find(token) is None
    cut_off()
    assert login(computer, pin="1111").status_code == 503


def test_the_server_decides_the_pin_and_the_role(computer, cut_off):
    service.create("Dr Espérance Mbuyi", "1111", Role.ADMINISTRATOR, by="test")
    assert login(computer).json()["account"]["role"] == "doctor"
    cut_off()
    assert login(computer, pin="1111").status_code == 401
    assert login(computer).json()["account"]["role"] == "doctor"


def test_another_server_never_receives_the_pin(computer, monkeypatch, settings_override):
    assert login(computer).status_code == 200
    settings_override(HOSPITAL_SERVER_CODE="A" * 16)
    monkeypatch.setattr(connection.HTTPSConnection, "request", lambda *a, **k: pytest.fail("sent the PIN"))
    res = login(computer)  # refused, even though this computer knows the account
    assert res.status_code == 503
    assert "son code est différent" in res.json()["detail"]["message"]


def test_accounts_are_managed_on_the_server_from_any_computer(computer, cut_off):
    chef = signed_in(computer, "Chef")
    res = computer.post("/api/accounts", {"name": "Dr Kabila", "password": "1357", "role": "doctor"},
                        "application/json", headers=chef)
    assert res.status_code == 201, res.content
    assert not Account.objects.filter(name="Dr Kabila").exists()  # there, not here
    kabila = signed_in(computer, "Dr Kabila", "1357")
    assert computer.get("/api/accounts", headers=kabila).status_code == 403

    path = f"/api/accounts/{res.json()['id']}"
    assert computer.patch(path, {"active": False}, "application/json", headers=chef).json()["active"] is False
    assert login(computer, "Dr Kabila", "1357").status_code == 401
    log = computer.get("/api/events", headers=chef).json()
    assert ("Chef", "Compte créé", "Dr Kabila, Médecin") in [(e["who"], e["action"], e["about"]) for e in log]

    cut_off()
    res = computer.get("/api/accounts", headers=chef)
    assert res.status_code == 503
    offline = signed_in(computer, "Chef")
    assert "connecté sans le serveur" in computer.get("/api/accounts", headers=offline).json()["detail"]["message"]


def test_changing_ones_own_pin_changes_it_everywhere(server, computer, cut_off):
    server.menu(*create("Dr Tshala", DOCTOR))
    tshala = signed_in(computer, "Dr Tshala")

    def change(current, new):
        return computer.post("/api/auth/pin", {"current": current, "new": new}, "application/json", headers=tshala)

    assert change("0000", "1111").status_code == 400
    assert change(PIN, "1111").status_code == 204
    assert login(computer, "Dr Tshala").status_code == 401
    assert computer.post("/api/auth/pin", {"current": "1111", "new": "2222"}, "application/json",
                         headers=tshala).status_code == 204  # still signed in
    cut_off()
    assert login(computer, "Dr Tshala", "2222").status_code == 200


def test_an_account_closed_on_the_server_is_signed_out_here(server, computer):
    server.menu(*create("Adjoint", ADMINISTRATOR))
    adjoint = signed_in(computer, "Adjoint")
    server.menu("5", "Adjoint")
    assert computer.get("/api/accounts", headers=adjoint).status_code == 401
    assert computer.get("/api/accounts", headers=adjoint).status_code == 401


def test_signing_out_ends_both_logins(computer):
    chef = signed_in(computer, "Chef")
    there = {"token": hospital_link.logins.all()[-1][1]}
    assert computer.post("/api/auth/logout", headers=chef).status_code == 204
    assert connection.ask("GET", "/api/accounts", **there)[0] == 401


def test_the_lock_of_the_server_is_passed_on(server, computer):
    server.menu(*create("Dr Bloqué", DOCTOR))
    for status in (401, 401, 401, 401, 429):
        res = login(computer, "Dr Bloqué", "0000")
        assert res.status_code == status
    assert "bloqué 15 minutes" in res.json()["detail"]["message"]


def register(client, name, pin=PIN):
    return client.post("/api/auth/register", {"name": name, "password": pin}, "application/json")


def test_a_computer_creates_accounts_on_the_hospital_server_once_it_has_a_licence(server, computer):
    res = register(computer, "Dr Nouveau")
    assert res.status_code == 400 and "pas de licence" in res.json()["detail"]["message"]
    chef = signed_in(computer, "Chef")
    assert computer.patch("/api/central", {"licence": licence()}, "application/json", headers=chef).status_code == 200
    try:
        res = register(computer, "Dr Nouveau")
        assert res.status_code == 200
        assert res.json()["account"] == {"name": "Dr Nouveau", "role": "doctor"}
        assert Account.objects.get(name="Dr Nouveau").role == Role.DOCTOR  # known here, for when the server is down
        assert register(computer, "dr nouveau").status_code == 400  # the name is taken, on the server
        assert "- Dr Nouveau, Médecin" in server.menu("1")
    finally:
        computer.delete("/api/central", headers=chef)


def test_the_first_account_made_from_a_computer_is_the_administrator(tmp_path, db, settings_override, monkeypatch):
    cache.clear()
    monkeypatch.setattr(hospital_link, "logins", hospital_link.Logins())
    empty = Server(tmp_path)
    empty.start()
    try:
        settings_override(HOSPITAL_SERVER=empty.address, STANDALONE=True, HOSPITAL_SERVER_CODE=server_code(tmp_path))
        computer = Client(headers={"host": "127.0.0.1"})
        res = register(computer, "Chef")
        assert res.json()["account"] == {"name": "Chef", "role": "administrator"}
        assert register(computer, "Dr Kabila").status_code == 400  # no licence
        headers = {"authorization": f"Bearer {res.json()['token']}"}
        res = computer.post("/api/accounts", {"name": "Adjoint", "password": PIN, "role": "administrator"},
                            "application/json", headers=headers)
        assert res.status_code == 201  # the administrator makes others
        assert "- Chef, Administrateur" in empty.menu("1")
    finally:
        empty.stop()


def test_an_older_hospital_server_says_it_must_be_updated(computer, monkeypatch):
    monkeypatch.setattr(connection, "ask", lambda *args, **kwargs: (404, None))
    res = register(computer, "Dr Nouveau")
    assert res.status_code == 503 and "mettre à jour" in res.json()["detail"]["message"]


OLD_SERVER = {"LINK": 3, "OLDEST": 3}  # this computer was updated, and no longer understands the server
OLD_COMPUTER = {"LINK": 0, "OLDEST": 0}  # the server was updated, and no longer understands this computer


@pytest.mark.parametrize(("change", "to_update"), [
    (OLD_SERVER, "mettre à jour le serveur"), (OLD_COMPUTER, "mettre à jour cet ordinateur")])
def test_incompatible_versions_say_what_to_update_and_do_not_stop_the_work(computer, monkeypatch, change, to_update):
    assert "warning" not in login(computer).json()["account"]
    chef = signed_in(computer, "Chef")
    for name, value in change.items():
        monkeypatch.setattr(versions, name, value)

    known = login(computer)  # already used here: can work, and is told
    assert known.status_code == 200
    assert to_update in known.json()["account"]["warning"]
    assert login(computer, pin="0000").status_code == 401
    unknown = login(computer, name="Adjoint")
    assert unknown.status_code == 503
    assert to_update in unknown.json()["detail"]["message"]

    res = computer.get("/api/accounts", headers=chef)  # signed in before the update
    assert (res.status_code, to_update in res.json()["detail"]["message"]) == (503, True)
    assert hospital_link.relay([]) is False  # what waits for TALA Central is kept


def test_a_computer_that_still_understands_an_older_server_works_with_it(computer, monkeypatch):
    monkeypatch.setattr(versions, "LINK", 3)
    assert "warning" not in login(computer).json()["account"]


def test_the_server_does_not_read_what_an_old_computer_sends(computer, monkeypatch):
    monkeypatch.setattr(versions, "check_server", lambda answer: None)
    monkeypatch.setattr(versions, "LINK", 0)
    status, body = connection.ask("POST", "/api/auth/login", {"name": "Chef", "password": PIN})
    assert status == 426
    assert "mettre à jour" in body["detail"]["message"]
    assert connection.ask("GET", "/api/health")[0] == 200  # the app's connection test


def test_version_1_1_0_which_says_nothing_still_works(computer, monkeypatch):
    versions.check_server({})  # its server
    monkeypatch.setattr(versions, "headers", dict)  # its app
    assert connection.ask("POST", "/api/auth/login", {"name": "Chef", "password": PIN})[0] == 200


def test_once_the_link_changes_version_1_1_0_is_too_old(monkeypatch):
    monkeypatch.setattr(versions, "LINK", 2)
    versions.check_server({})
    monkeypatch.setattr(versions, "OLDEST", 2)
    for old in ({}, {"X-Tala-Link": "x"}, {"X-Tala-Link": "-1"}, {"X-Tala-Link": "9" * 5000}):
        with pytest.raises(versions.IncompatibleVersions, match="version 1.1.0"):
            versions.check_server(old)


def test_a_request_for_help_from_a_computer_is_kept_by_the_hospital_server(computer):
    chef = signed_in(computer, "Chef")
    res = computer.post("/api/help", {"message": "L'analyse ne finit pas.", "include_logs": True}, "application/json",
                        headers=chef)
    assert res.status_code == 400  # this hospital server is not connected to TALA Central: it says so
    assert "pas connecté à TALA Central" in res.json()["detail"]["message"]
    assert computer.get("/api/help", headers=chef).json() == []
    assert computer.get("/api/help", headers=signed_in(computer)).status_code == 403  # a doctor


def test_it_only_handles_accounts(computer):
    assert connection.ask("GET", "/api/health") == (200, {"status": "ok", "server": "hospital"})
    for path in ("/api/breast/analyses", "/api/breast/demo-cases"):
        assert connection.ask("POST", path)[0] == 404


def test_the_menu_manages_the_accounts(server):
    shown = server.menu(*create("Bukavu", ADMINISTRATOR), *create("BUKAVU", DOCTOR), *create("Uvira", "3"),
                        "2", "Uvira", PIN, "1111", "3", "bukavu", "1357", "1357", "4", "bukavu", DOCTOR,
                        "5", "bukavu", "1", "5", "Personne", "6", "10", "1.0.0", "3.0.0", "")
    for expected in ("Compte créé : Bukavu, Administrateur", "Un compte a déjà ce nom", "Tapez 1 ou 2",
                     "sont différents", "Code PIN changé : Bukavu", "Bukavu : Médecin", "Compte fermé : Bukavu",
                     "- Bukavu, Médecin (fermé)", "Aucun compte n'a ce nom", "Serveur : Compte fermé (Bukavu)",
                     "Ses notes ne sont pas dans ce programme", "Autres versions : 1.2.0, 1.1.0, 1.0.0",
                     "Première version", "Pas de notes pour cette version"):
        assert expected in shown, expected
    assert readable(server_code(server.folder)) in shown


def test_a_backup_restores_everything_on_another_server(tmp_path):
    """The computer is lost: a new one, the last copy and the code written down are enough."""
    lost, copies = Server(tmp_path / "lost"), tmp_path / "copies"
    copies.mkdir()
    lost.start()
    try:
        shown = lost.menu(*create("Chef", ADMINISTRATOR), "7", str(tmp_path / "absent"), "7", str(copies))
    finally:
        lost.stop()
    assert "Ce dossier n'existe pas" in shown
    [backup_code] = set(re.findall(r"Code de sauvegarde : (\S{29})", shown))
    [copy] = copies.iterdir()
    assert b"Chef" not in copy.read_bytes() and b"PRIVATE KEY" not in copy.read_bytes()
    identity = server_code(lost.folder)

    new = Server(tmp_path / "new")
    new.start()
    try:
        assert server_code(new.folder) != identity
        refused = new.menu(*create("Temporaire", ADMINISTRATOR), "8", str(copy), "A" * 25, "OUI", "1")
        assert "Le code de sauvegarde est incorrect" in refused and "- Temporaire" in refused
        assert "Sauvegarde restaurée" in new.menu("8", str(copy), backup_code.lower(), "OUI")
        assert new.process.wait(timeout=60) == 1  # Windows starts it again
        new.start()
        assert server_code(new.folder) == identity  # the computers accept it as before
        shown = new.menu("1")
        assert "- Chef, Administrateur" in shown and "Temporaire" not in shown
    finally:
        new.stop()


def test_an_old_backup_restored_on_the_same_server_is_converted(tmp_path):
    """Its certificate is the same: the server must start again all the same, to convert the old database."""
    server = Server(tmp_path)
    server.start()
    shown = server.menu(*create("Chef", ADMINISTRATOR))
    with database.connect(tmp_path, database.port_in_use(tmp_path)) as db:
        # As an older version would have saved it.
        db.execute("DROP TABLE central_outgoing, central_link, central_helprequest")
        db.execute("DELETE FROM django_migrations WHERE app = 'central'")
    shown = server.menu("7", "")
    [backup_code] = re.findall(r"Code de sauvegarde : (\S{29})", shown)
    [old] = re.findall(r"Sauvegarde faite : (.+)", shown)
    assert "Sauvegarde restaurée" in server.menu("8", old, backup_code, "OUI")
    assert server.process.wait(timeout=60) == 1  # Windows starts it again
    server.start()
    with database.connect(tmp_path, database.port_in_use(tmp_path)) as db:
        assert db.execute("SELECT count(*) FROM central_link").fetchone() == (0,)
    assert "- Chef" in server.menu("1")
    server.stop()


def test_postgresql_stops_with_the_server_and_is_taken_over_after_a_crash(tmp_path):
    server = Server(tmp_path)
    server.start()
    server.menu(*create("Chef", ADMINISTRATOR))
    server.process.kill()
    server.process.wait()
    server.start()
    assert "- Chef" in server.menu("1")
    server.stop()
    assert not (tmp_path / "postgres" / "postmaster.pid").exists()
    assert database.port_in_use(tmp_path) is None


def test_the_installer_of_a_new_version_can_ask_for_a_backup(server, tmp_path):
    def ask_for_backup(folder):
        return subprocess.run([*PROGRAM, "backup", "--data-dir", str(folder)], capture_output=True, text=True,
                              timeout=60)

    done = ask_for_backup(server.folder)
    assert done.returncode == 0, done.stderr
    assert "avant-mise-a-jour.talabackup" in done.stdout
    assert os.path.getsize(done.stdout.strip()) > 1000
    assert ask_for_backup(tmp_path).returncode == 1  # not running: the installer then stops
    assert list(tmp_path.iterdir()) == []


def test_a_new_version_backs_up_before_it_converts_the_database(tmp_path):
    server = Server(tmp_path)
    server.start()
    server.menu(*create("Chef", ADMINISTRATOR))
    port = database.port_in_use(tmp_path)
    with database.connect(tmp_path, port) as db:  # as left by an older version
        db.execute("DROP TABLE central_outgoing, central_link, central_helprequest")
        db.execute("DELETE FROM django_migrations WHERE app = 'central'")
    server.stop()
    backups = tmp_path / "backups"
    for file in backups.iterdir():
        os.utime(file, (time.time() - 7200,) * 2)

    code = (tmp_path / "backup.code").read_text()
    (tmp_path / "backup.code").unlink()  # the backup cannot be made: nothing is converted, and it does not start
    (tmp_path / "backup.code").mkdir()
    with pytest.raises(AssertionError):
        server.start()
    (tmp_path / "backup.code").rmdir()
    (tmp_path / "backup.code").write_text(code)

    server.start()
    try:
        [made] = backups.glob("*-avant-mise-a-jour.talabackup")
        assert "- Chef" in server.menu("1")
    finally:
        server.stop()
    server.start()  # nothing to convert any more
    server.stop()
    assert list(backups.glob("*-avant-mise-a-jour.talabackup")) == [made]


def test_backups_are_made_daily_and_old_ones_deleted(tmp_path):
    assert backup.due(tmp_path)
    (tmp_path / "backups").mkdir()
    made = tmp_path / "backups" / "tala-2026-01-01-000000.talabackup"
    made.touch()
    assert not backup.due(tmp_path)
    os.utime(made, (time.time() - 90000,) * 2)
    assert backup.due(tmp_path)
    os.utime(made, (time.time() + 90000,) * 2)  # the clock was wrong
    assert backup.due(tmp_path)


def test_a_copy_that_fails_is_reported(tmp_path):
    target = tmp_path / "usb"
    target.mkdir()
    backup.copy_to(tmp_path, str(target))
    target.rmdir()
    file = tmp_path / "tala.talabackup"
    file.touch()
    backup.copy(tmp_path, file)
    assert "a échoué" in backup.state(tmp_path)["problem"]
    target.mkdir()
    backup.copy(tmp_path, file)
    assert backup.state(tmp_path)["problem"] == ""


@pytest.mark.skipif(sys.platform == "win32", reason="the installer sets the permissions on Windows")
def test_the_private_key_is_readable_by_its_owner_only(tmp_path):
    create_certificate(tmp_path / "certificate.pem")
    assert (tmp_path / "certificate.pem").stat().st_mode & 0o077 == 0


def test_it_needs_neither_the_model_nor_the_queue():
    """Its package has none of these libraries: packaging/tala_hospital_server.spec."""
    heavy = "{'torch', 'cv2', 'celery', 'redis', 'pydicom', 'mammofm'}"
    code = ("import os, sys, django; os.environ.update(DJANGO_SETTINGS_MODULE='tala.api.settings',"
            " TALA_IS_HOSPITAL_SERVER='1'); import tala.hospital_server.main; django.setup();"
            f" import tala.hospital_server.menu, tala.hospital_server.server; assert not {heavy} & set(sys.modules)")
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)


def test_the_code_can_be_typed_in_any_form():
    assert normalise(" k7qf-2m9x ABCD efgh ") == "K7QF2M9XABCDEFGH"
