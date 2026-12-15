import io
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import Client
from django.utils import timezone

from tala.accounts.management.commands import create_hospital
from tala.accounts.models import Hospital, Session

PASSWORD = "4826"


@pytest.fixture
def hospital(db):
    cache.clear()  # the login limit counts there
    return Hospital.objects.create_hospital("Hôpital Général de Goma", PASSWORD)


@pytest.fixture
def client():
    return Client(headers={"host": "127.0.0.1"})


def login(client, name="Hôpital Général de Goma", password=PASSWORD, **kwargs):
    return client.post("/api/auth/login", {"name": name, "password": password}, "application/json", **kwargs)


def logout_status(client, token):
    """Logout is the simplest endpoint that needs a login and no model."""
    return client.post("/api/auth/logout", headers={"authorization": f"Bearer {token}"}).status_code


def test_login_gives_a_token_that_works_until_logout(client, hospital):
    res = login(client, name=" hopital general de  GOMA ")  # capitals, accents and spaces do not matter
    assert res.status_code == 200
    assert res.json()["hospital"] == {"name": "Hôpital Général de Goma"}
    token = res.json()["token"]
    assert not Session.objects.filter(token_hash=token).exists()  # only its hash is stored
    assert logout_status(client, token) == 204
    assert logout_status(client, token) == 401


def test_wrong_password_unknown_and_inactive_accounts_look_the_same(client, hospital):
    Hospital.objects.create_hospital("Fermé", PASSWORD)
    Hospital.objects.filter(username="ferme").update(is_active=False)
    answers = [login(client, password="0000"), login(client, name="Inconnu"), login(client, name="Fermé")]
    assert {(r.status_code, r.json()["detail"]["message"]) for r in answers} == {
        (401, "Nom de l'hôpital ou code PIN incorrect.")}


def test_malformed_logins_are_refused(client, hospital):
    for body in ({}, [], {"name": "x"}, {"name": ["x"], "password": {}}):
        res = client.post("/api/auth/login", body, "application/json")
        assert res.status_code == 400
        assert res.json()["detail"]["message"] == "Indiquez le nom de l'hôpital et le code PIN."


def test_password_guessing_is_slowed_down(client, hospital):
    for i in range(10):
        # A forged address must not escape the limit.
        assert login(client, password="0000", headers={"x-forwarded-for": f"10.0.0.{i}"}).status_code == 401
    res = login(client)
    assert res.status_code == 429
    assert "Trop de tentatives" in res.json()["detail"]["message"]


@pytest.mark.parametrize(("method", "path"), [
    ("post", "/api/breast/analyses"), ("get", "/api/breast/demo-cases"),
    ("post", "/api/breast/demo-cases/A/analyses"), ("post", "/api/auth/logout"),
])
def test_everything_but_health_and_login_needs_a_login(client, hospital, method, path):
    for headers in ({}, {"authorization": "Bearer faux"}, {"authorization": "Bearer"}, {"authorization": "Bearer é"}):
        res = getattr(client, method)(path, headers=headers)
        assert res.status_code == 401
        assert "onnectez-vous" in res.json()["detail"]["message"]
    assert client.get("/api/health").status_code == 200


def test_an_upload_without_login_is_never_analysed(client, hospital, monkeypatch):
    monkeypatch.setattr("tala.api.container.use_cases", lambda: pytest.fail("analysed"))
    assert client.post("/api/breast/analyses", {"files": [SimpleUploadedFile("L1.dcm", b"x")]}).status_code == 401


def test_sessions_end_on_expiry_deactivation_and_password_change(client, hospital):
    token = Session.open(hospital)
    Session.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert logout_status(client, token) == 401

    token = Session.open(hospital)
    Hospital.objects.update(is_active=False)
    assert logout_status(client, token) == 401
    Hospital.objects.update(is_active=True)

    token = Session.open(hospital)
    hospital.set_password("1357")
    hospital.save()
    assert logout_status(client, token) == 401


def test_create_hospital_command(client, db, monkeypatch):
    cache.clear()

    def create(name, *pins):
        answers = iter(pins)
        monkeypatch.setattr("builtins.input", lambda _: name)
        monkeypatch.setattr(create_hospital, "getpass", lambda _: next(answers))
        call_command("create_hospital", stdout=io.StringIO())

    create("Hôpital Général de Goma", PASSWORD, PASSWORD)
    assert Hospital.objects.get().username == "hopital-general-de-goma"
    assert login(client).status_code == 200
    for args in (("HOPITAL GENERAL DE GOMA",), ("  ",), ("!?",), ("Bukavu", "482", "482"), ("Bukavu", "48261", "48261"),
                 ("Bukavu", "48a6", "48a6"), ("Bukavu", PASSWORD, "4827")):
        with pytest.raises(CommandError):
            create(*args)
    assert Hospital.objects.count() == 1


def setup(client, name="Hôpital Général de Goma", password=PASSWORD):
    return client.post("/api/auth/setup", {"name": name, "password": password}, "application/json")


def test_the_installed_app_creates_its_first_account_once(client, db, settings_override):
    cache.clear()
    settings_override(STANDALONE=True)
    for name, pin in (("", PASSWORD), ("!?", PASSWORD), ("Goma", "482"), ("Goma", "48a6")):
        assert setup(client, name, pin).status_code == 400
    res = setup(client)
    assert res.json()["hospital"] == {"name": "Hôpital Général de Goma"}
    assert logout_status(client, res.json()["token"]) == 204
    assert login(client).status_code == 200
    assert setup(client, "Autre").status_code == 404
    assert Hospital.objects.count() == 1


def test_a_web_page_cannot_create_the_account(client, db, settings_override):
    """A page may post a form to 127.0.0.1 without asking, but not JSON."""
    cache.clear()
    settings_override(STANDALONE=True)
    res = client.post("/api/auth/setup", {"name": "Goma", "password": PASSWORD})  # multipart
    assert res.status_code == 415
    assert not Hospital.objects.exists()


def test_a_shared_server_never_lets_the_app_create_an_account(client, db):
    cache.clear()
    assert setup(client).status_code == 404
    assert not Hospital.objects.exists()
