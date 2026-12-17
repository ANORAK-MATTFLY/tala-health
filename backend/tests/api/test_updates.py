"""Updates: on a computer alone, and on one connected to a hospital server, which is real."""
import base64
import hashlib
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core.cache import cache
from django.test import Client

from tala.accounts import service as accounts
from tala.accounts.models import Event, Role, Session
from tala.central import service as central
from tala.central.models import Link
from tala.hospital_link import connection
from tala.hospital_link import service as hospital_link
from tala.hospital_server.identity import server_code
from tala.updates import service, store
from tala.updates.manifest import read
from tala.updates.models import Update
from tala.updates.receiver import Receiver
from tests.api.test_hospital_server import ADMINISTRATOR, DOCTOR, Server, create
from tests.unit.test_update_files import CONTENT, PUBLIC, entry, signed

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packaging"))
import sign_release  # noqa: E402

STICK_NOTES = "# TALA Health 9.1.0\n\n## Des notes\n\n- **Tout** est plus clair."
FILES = {"windows": entry(), "server": entry(b"serveur" * 1000, "Server.exe")}


@pytest.fixture
def here(db, settings_override, tmp_path, monkeypatch):
    cache.clear()
    monkeypatch.setattr(service, "receiver", Receiver())
    settings_override(STANDALONE=True, UPDATE_PUBLIC_KEY=PUBLIC, UPDATES_DIR=tmp_path / "updates")
    monkeypatch.setattr(service, "this_system", lambda: "windows")


def as_client(name, role):
    token = Session.open(accounts.create(name, "4826", role, by="test"))
    return Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"})


def post(client, what):
    return client.post(f"/api/updates/{what}", {}, "application/json")


def test_nothing_is_downloaded_or_installed_without_an_administrator(here, monkeypatch):
    chef, doctor = as_client("Chef", Role.ADMINISTRATOR), as_client("Dr Mbuyi", Role.DOCTOR)
    assert chef.get("/api/updates").json() == {"version": "0.0.0", "available": None, "installable": False}
    assert post(chef, "approval").status_code == 400
    service.announce(signed(files=FILES))
    state = doctor.get("/api/updates").json()
    assert state["available"] == {"version": "9.1.0", "notes": "Mieux", "release_notes": ""}
    assert (state["approved"], state["ready"], state["installable"]) == (False, False, False)
    assert "manifest" not in state
    assert post(doctor, "approval").status_code == 403
    with pytest.raises(service.UpdateProblem, match="autoriser"):
        service.receive("windows", lambda start: pytest.fail("downloaded"))
    assert post(chef, "installer").status_code == 400

    assert post(chef, "approval").json()["approved"] is True
    assert Event.objects.latest("pk").about == "Version 9.1.0"
    service.receive("windows", lambda start: [CONTENT[start:]])
    assert doctor.get("/api/updates").json()["installable"] is True
    assert Path(post(doctor, "installer").json()["path"]).read_bytes() == CONTENT


def test_an_installer_changed_while_it_waited_is_never_started(here):
    chef = as_client("Chef", Role.ADMINISTRATOR)
    manifest = service.announce(signed(files=FILES))
    post(chef, "approval")
    service.receive("windows", lambda start: [CONTENT[start:]])
    store.path(manifest, manifest.files["windows"]).write_bytes(b"x" * len(CONTENT))
    res = post(chef, "installer")
    assert res.status_code == 400
    assert "a été modifié" in res.json()["detail"]["message"]
    assert chef.get("/api/updates").json()["installable"] is False


def test_a_newer_update_must_be_allowed_again_and_an_older_one_is_ignored(here, monkeypatch):
    service.announce(signed("9.1.0"))
    service.approve("Chef")
    service.announce(signed("9.1.0"))
    service.announce(signed("9.0.0"))
    update, manifest = service.known()
    assert (manifest.version, update.approved_by) == ("9.1.0", "Chef")
    service.announce(signed("9.2.0"))
    update, manifest = service.known()
    assert (manifest.version, update.approved_by) == ("9.2.0", "")
    monkeypatch.setattr(service, "version", lambda: "9.2.0")
    assert service.state("windows")["available"] is None  # installed
    monkeypatch.setattr(service, "version", lambda: "9.3.0")
    with pytest.raises(service.UpdateProblem, match="plus ancienne"):
        service.announce(signed("9.2.0"))


def test_tala_central_announces_it_but_cannot_make_one(here):
    body = {"hospital": "HGR Goma", "licence": "", "images_allowed": False}
    changed = signed()[:-8] + "AAAAAAAA"
    central.take_answer(Link.get(), {**body, "release": {"version": "9.1.0", "notes": "", "manifest": changed}})
    assert Update.objects.count() == 0
    central.take_answer(Link.get(), {**body, "release": {"version": "9.1.0", "notes": ""}})  # an older TALA Central
    central.take_answer(Link.get(), {**body, "release": {"version": "9.1.0", "notes": "", "manifest": signed()}})
    assert service.state("windows")["available"]["version"] == "9.1.0"


@pytest.mark.parametrize("understands_range", [True, False])
def test_a_download_from_the_internet_continues_after_a_cut(here, understands_range):
    asked = []

    class Files(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.headers["Range"])
            wanted = self.headers["Range"] if understands_range else None
            start = int(re.search(r"\d+", wanted)[0]) if wanted else 0
            self.send_response(206 if start else 200)
            self.send_header("Content-Length", str(len(CONTENT) - start))
            self.end_headers()
            self.wfile.write(CONTENT[start:3_000_000] if len(asked) == 1 else CONTENT[start:])

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Files)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    manifest = read(signed(), PUBLIC)
    file = manifest.files["windows"]
    url = f"http://127.0.0.1:{server.server_port}/Setup.exe"
    try:
        with pytest.raises((OSError, ValueError)):
            store.receive(manifest, file, store.from_url(url))
        assert 0 < store.received(manifest, file) < file.size
        assert store.receive(manifest, file, store.from_url(url)).read_bytes() == CONTENT
    finally:
        server.shutdown()
        server.server_close()
    assert asked[0] is None and asked[1].startswith("bytes=")


@pytest.fixture(scope="module")
def stick(tmp_path_factory):
    folder = tmp_path_factory.mktemp("usb")
    (folder / "tala-9.1.0.talaupdate").write_text(signed(files=FILES, release_notes=STICK_NOTES))
    (folder / "Setup.exe").write_bytes(CONTENT)
    (folder / "Server.exe").write_bytes(b"serveur" * 1000)
    return folder


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    os.environ["TALA_UPDATE_PUBLIC_KEY"] = PUBLIC
    server = Server(tmp_path_factory.mktemp("hospital-server"))
    server.start()
    try:
        server.menu(*create("Chef", ADMINISTRATOR), *create("Dr Mbuyi", DOCTOR))
        yield server
    finally:
        server.stop()
        del os.environ["TALA_UPDATE_PUBLIC_KEY"]


def test_computers_get_it_from_their_hospital_server(here, server, stick, settings_override, monkeypatch, tmp_path):
    settings_override(HOSPITAL_SERVER=server.address, HOSPITAL_SERVER_CODE=server_code(server.folder))
    monkeypatch.setattr(hospital_link, "logins", hospital_link.Logins())

    def signed_in(name):
        token = Client(headers={"host": "127.0.0.1"}).post(
            "/api/auth/login", {"name": name, "password": "4826"}, "application/json").json()["token"]
        return Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"})

    doctor, chef = signed_in("Dr Mbuyi"), signed_in("Chef")
    assert doctor.get("/api/updates").json()["available"] is None

    assert "Aucune mise à jour TALA dans ce dossier" in server.menu("9", str(tmp_path))
    shown = server.menu("9", str(stick), "non")  # brought on a USB stick, not allowed yet
    assert "Version 9.1.0 copiée pour : windows, server" in shown
    assert "DES NOTES" in shown and "  • Tout est plus clair." in shown  # read before it is allowed
    state = doctor.get("/api/updates").json()
    assert (state["available"]["version"], state["approved"], state["ready"]) == ("9.1.0", False, True)
    assert connection.call("GET", "/api/updates/piece?system=windows&version=9.1.0&from=0",
                           token=hospital_link.logins.all()[0][1])[0] == 400
    assert post(doctor, "approval").status_code == 403
    assert post(chef, "approval").json()["approved"] is True
    assert "Mise à jour autorisée (Version 9.1.0" in server.menu("6")

    assert doctor.get("/api/updates").json()["installable"] is False
    post(doctor, "preparation")
    deadline = time.time() + 30
    while not (state := doctor.get("/api/updates").json())["installable"]:
        assert time.time() < deadline, state
        time.sleep(0.1)
    target = Path(post(doctor, "installer").json()["path"])
    assert target.read_bytes() == CONTENT and target.is_relative_to(tmp_path)

    settings_override(HOSPITAL_SERVER="127.0.0.1:1")  # cut off: nothing to offer, and no error
    assert doctor.get("/api/updates").json()["available"] is None


def test_the_full_notes_come_with_the_signature_but_a_version_signed_without_them_still_works(here):
    chef = as_client("Chef", Role.ADMINISTRATOR)
    service.announce(signed("9.1.0", files=FILES))
    assert chef.get("/api/updates").json()["available"]["release_notes"] == ""
    service.announce(signed("9.2.0", files=FILES, release_notes=STICK_NOTES))
    assert chef.get("/api/updates").json()["available"]["release_notes"] == STICK_NOTES
    for wrong in (["liste"], "x" * 20_001):
        with pytest.raises(service.UpdateProblem):
            service.announce(signed("9.3.0", files=FILES, release_notes=wrong))


def test_a_computer_does_not_trust_its_hospital_server(here, monkeypatch, settings_override):
    settings_override(HOSPITAL_SERVER="x")
    theirs = {"available": {"version": "9.1.0", "notes": ""}, "approved": True, "ready": True, "progress": 1,
              "problem": "", "manifest": signed(prefix="TALA1")}
    monkeypatch.setattr(hospital_link, "ask", lambda *a: type("R", (), {"status_code": 200, "data": theirs}))
    doctor = as_client("Dr Mbuyi", Role.DOCTOR)
    assert doctor.get("/api/updates").json() == {"version": "0.0.0", "available": None}
    monkeypatch.setattr(hospital_link, "ask", lambda *a: type("R", (), {"status_code": 404, "data": None}))
    assert doctor.get("/api/updates").json()["available"] is None  # a server from before updates


def test_the_signing_tool_makes_what_hospitals_accept(tmp_path, monkeypatch, settings_override):
    public = tmp_path / "update_key.txt"
    public.touch()
    monkeypatch.setattr(sign_release, "PUBLIC_KEY", public)
    key, folder = tmp_path / "tala.key", tmp_path / "installers"
    folder.mkdir()
    (folder / "TALA-Health-Setup.exe").write_bytes(CONTENT)
    sign_release.make_key(key)
    assert key.read_text().strip() not in public.read_text()
    with pytest.raises(SystemExit, match="do not replace"):
        sign_release.make_key(tmp_path / "other.key")

    other = tmp_path / "other.key"
    other.write_text(base64.b64encode(Ed25519PrivateKey.generate().private_bytes_raw()).decode())
    with pytest.raises(SystemExit, match="Hospitals would refuse"):
        sign_release.sign(other, "1.2.0", folder, "", "")
    with pytest.raises(SystemExit, match="No release notes for 1.2.0"):
        sign_release.sign(key, "1.2.0", folder, "", "", tmp_path)
    (tmp_path / "1.2.0.md").write_text("# TALA Health 1.2.0\n\n*Date*\n\n- **Plus** rapide", encoding="utf-8")
    made = sign_release.sign(key, "1.2.0", folder, "Plus rapide", "https://files.example.org/1.2.0/", tmp_path)
    manifest = read(made.read_text(), public.read_text().strip())
    assert manifest.release_notes.startswith("# TALA Health 1.2.0")
    assert list(manifest.files) == ["windows"]
    assert manifest.files["windows"].url == "https://files.example.org/1.2.0/TALA-Health-Setup.exe"


def test_a_published_version_is_fetched_checked_and_signed(tmp_path, monkeypatch, capsys):
    public, key, folder = tmp_path / "update_key.txt", tmp_path / "tala.key", tmp_path / "1.2.0"
    public.touch()
    monkeypatch.setattr(sign_release, "PUBLIC_KEY", public)
    sign_release.make_key(key)
    built = {name: name.encode() * 100 for name in sign_release.INSTALLERS.values()}
    published, served, downloads = dict(built), dict(built), []

    def github(*args):
        if args[1] == "view":
            return json.dumps({"isDraft": False, "assets": [
                {"name": n, "size": len(c), "digest": f"sha256:{hashlib.sha256(c).hexdigest()}"}
                for n, c in published.items()]})
        name = args[args.index("--pattern") + 1]
        downloads.append(name)
        (folder / name).write_bytes(served[name])
        return ""

    monkeypatch.setattr(sign_release, "github", github)
    monkeypatch.setattr(sign_release, "NOTES", tmp_path)
    (tmp_path / "1.2.0.md").write_text("# TALA Health 1.2.0", encoding="utf-8")
    served["TALA-Health.dmg"] = b"cut"
    with pytest.raises(SystemExit, match="not the file that GitHub built"):
        sign_release.release(key, "1.2.0", folder, "Mieux", "")
    assert not list(folder.glob("*.talaupdate"))

    served["TALA-Health.dmg"] = built["TALA-Health.dmg"]
    downloads.clear()
    sign_release.release(key, "1.2.0", folder, "Mieux", "")
    assert downloads == ["TALA-Health.dmg", "TALA-Health-Server-Setup.exe"]  # not again what is already right
    manifest = read((folder / "tala-1.2.0.talaupdate").read_text(), public.read_text().strip())
    assert set(manifest.files) == {"windows", "macos", "server"}
    assert "USB stick" in capsys.readouterr().out

    del published["TALA-Health.dmg"]
    with pytest.raises(SystemExit, match="missing TALA-Health.dmg"):
        sign_release.release(key, "1.2.0", folder, "Mieux", "")
    with pytest.raises(SystemExit, match="The key is not here"):
        sign_release.release(tmp_path / "absent", "1.2.0", folder, "Mieux", "")


def test_the_address_comes_from_tala_central(here, monkeypatch):
    """Asked again after a cut: a link only works for a while."""
    answers, asked = [], []
    monkeypatch.setattr(central.client, "call", lambda *a, **k: asked.append((a, k)) or answers.pop(0))
    cut = {"https://github/1": 3_000_000}
    monkeypatch.setattr(store, "from_url", lambda url: lambda start: [CONTENT[start:cut.get(url)]])
    service.announce(signed(files={"windows": entry(url="")}))
    service.approve("Chef")

    service.download("windows", central.update_url)  # not connected to TALA Central
    assert "clé USB" in service.state("windows")["problem"]
    Link.objects.create(pk=1, address="https://central.tala.cd", key="cle")
    for answer, problem in (((404, {"message": "Pas proposée."}), "Pas proposée."),
                            ((500, None), "continuera tout seul"),
                            ((200, {"url": "https://github/1"}), "continuera tout seul")):
        answers.append(answer)
        service.download("windows", central.update_url)
        assert problem in service.state("windows")["problem"]
    answers.append((200, {"url": "https://github/2"}))
    service.download("windows", central.update_url)
    assert service.state("windows")["ready"] is True
    assert asked[0] == (("https://central.tala.cd", "GET", "/api/v1/updates"),
                        {"key": "cle", "query": {"version": "9.1.0", "system": "windows"}})
