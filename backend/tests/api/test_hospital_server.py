"""The hospital server, and a computer that checks its logins there: both real, over HTTPS."""
import os
import socket
import subprocess
import sys
import time

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import clear_url_caches

from tala.accounts.models import Hospital, Session
from tala.api import hospital_link, hospital_server
from tala.shared.server_code import normalise, readable

PIN = "4826"


def run_menu(folder, *answers):
    """The administrator's menu, as its own program: it needs its own Django settings."""
    done = subprocess.run([sys.executable, "-m", "tala.api.hospital_server", "--data-dir", str(folder)],
                          input="\n".join([*answers, "0", ""]), capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    folder = tmp_path_factory.mktemp("hospital-server")
    assert "Compte créé : Hôpital de Goma" in run_menu(folder, "2", "Hôpital de Goma", PIN, PIN)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = subprocess.Popen([sys.executable, "-m", "tala.api.hospital_server", "run", "--data-dir", str(folder),
                                "--port", str(port)])
    try:
        deadline = time.time() + 30
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                assert process.poll() is None and time.time() < deadline, (folder / "server.log").read_text()
                time.sleep(0.1)
        yield folder, f"127.0.0.1:{port}"
    finally:
        process.kill()
        process.wait()


@pytest.fixture
def computer(server, db, settings_override):
    cache.clear()  # the login limit counts there
    folder, address = server
    settings_override(HOSPITAL_SERVER=address, HOSPITAL_SERVER_CODE=hospital_server.server_code(folder),
                      STANDALONE=True)
    return Client(headers={"host": "127.0.0.1"})


def login(client, name="hopital de goma", pin=PIN):
    return client.post("/api/auth/login", {"name": name, "password": pin}, "application/json")


def test_the_hospital_server_checks_logins(computer):
    res = login(computer)
    assert res.status_code == 200
    assert res.json()["hospital"] == {"name": "Hôpital de Goma"}
    assert Session.find(res.json()["token"]).hospital.name == "Hôpital de Goma"
    assert login(computer, pin="0000").status_code == 401
    assert login(computer, name="Inconnu").status_code == 401
    assert Hospital.objects.count() == 1


def test_known_accounts_can_sign_in_while_the_server_is_unreachable(computer, settings_override):
    assert login(computer).status_code == 200
    settings_override(HOSPITAL_SERVER="127.0.0.1:1")
    assert login(computer).status_code == 200
    for refused in (login(computer, pin="0000"), login(computer, name="Inconnu")):
        assert refused.status_code == 503
        assert "ne répond pas" in refused.json()["detail"]["message"]


def test_a_pin_changed_or_an_account_closed_on_the_server_stops_working_here(computer, settings_override):
    old = Hospital.objects.create_hospital("Hôpital de Goma", "1111")  # what this computer remembers
    token = Session.open(old)
    assert login(computer, pin="1111").status_code == 401
    assert Session.find(token) is None
    settings_override(HOSPITAL_SERVER="127.0.0.1:1")
    assert login(computer, pin="1111").status_code == 503


def test_a_new_pin_replaces_the_old_one_here(computer, settings_override):
    Hospital.objects.create_hospital("Hôpital de Goma", "1111")
    assert login(computer).status_code == 200
    settings_override(HOSPITAL_SERVER="127.0.0.1:1")
    assert login(computer, pin="1111").status_code == 503
    assert login(computer).status_code == 200


def test_another_server_never_receives_the_pin(computer, monkeypatch, settings_override):
    assert login(computer).status_code == 200
    settings_override(HOSPITAL_SERVER_CODE="A" * 16)
    monkeypatch.setattr(hospital_link.HTTPSConnection, "request", lambda *a, **k: pytest.fail("sent the PIN"))
    res = login(computer)  # refused, even though this computer knows the account
    assert res.status_code == 503
    assert "son code est différent" in res.json()["detail"]["message"]


def test_the_limit_of_the_server_is_passed_on(computer, monkeypatch):
    monkeypatch.setattr(hospital_link, "_ask", lambda name, pin: (429, {}))
    res = login(computer)
    assert res.status_code == 429
    assert "Trop de tentatives" in res.json()["detail"]["message"]


def test_no_account_is_created_on_a_connected_computer(computer):
    res = computer.post("/api/auth/setup", {"name": "Goma", "password": PIN}, "application/json")
    assert res.status_code == 404


def test_it_only_handles_accounts(db, settings_override):
    cache.clear()
    settings_override(ROOT_URLCONF="tala.api.hospital_server_urls", IS_HOSPITAL_SERVER=True)
    clear_url_caches()
    token = Session.open(Hospital.objects.create_hospital("Goma", PIN))
    client = Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"})
    assert client.get("/api/health").json() == {"status": "ok", "server": "hospital"}
    for path in ("/api/breast/analyses", "/api/breast/demo-cases", "/api/auth/setup"):
        assert client.post(path).status_code == 404


def test_the_menu_manages_the_accounts(tmp_path):
    shown = run_menu(tmp_path, "2", "Bukavu", PIN, PIN, "2", "BUKAVU", "2", "Uvira", "48a6", "2", "Uvira", PIN, "1111",
                     "3", "bukavu", "1357", "1357", "4", "bukavu", "1", "4", "Uvira")
    for expected in ("Compte créé : Bukavu", "Un compte a déjà ce nom", "exactement 4 chiffres", "sont différents",
                     "Code PIN changé : Bukavu", "Compte fermé : Bukavu", "- Bukavu (fermé)",
                     "Aucun compte n'a ce nom"):
        assert expected in shown
    code = readable(hospital_server.server_code(tmp_path))
    assert len(code) == 19 and code in shown
    assert code in run_menu(tmp_path)  # the same at each start: the computers rely on it


@pytest.mark.skipif(sys.platform == "win32", reason="the installer sets the permissions on Windows")
def test_the_private_key_is_readable_by_its_owner_only(tmp_path):
    hospital_server.create_certificate(tmp_path / "certificate.pem")
    assert (tmp_path / "certificate.pem").stat().st_mode & 0o077 == 0


def test_it_needs_neither_the_model_nor_the_queue():
    """Its package has none of these libraries: packaging/tala_hospital_server.spec."""
    heavy = "{'torch', 'cv2', 'celery', 'redis', 'pydicom', 'mammofm'}"
    code = ("import os, sys, django; os.environ.update(DJANGO_SETTINGS_MODULE='tala.api.settings',"
            " TALA_IS_HOSPITAL_SERVER='1'); import tala.api.hospital_server; django.setup();"
            f" import tala.api.hospital_server_urls; assert not {heavy} & set(sys.modules)")
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)


def test_the_code_can_be_typed_in_any_form():
    assert normalise(" k7qf-2m9x ABCD efgh ") == "K7QF2M9XABCDEFGH"
