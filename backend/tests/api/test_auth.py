import io
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import Client
from django.utils import timezone

from tala.accounts import service
from tala.accounts.management.commands import create_account
from tala.accounts.models import Account, Event, Role, Session
from tala.central.models import Link
from tests.api.test_central import PUBLIC_KEY, licence

PASSWORD = "4826"


@pytest.fixture
def account(db):
    cache.clear()  # the login limit counts there
    return service.create("Dr Espérance Mbuyi", PASSWORD, Role.DOCTOR, by="test")


@pytest.fixture
def client():
    return Client(headers={"host": "127.0.0.1"})


def login(client, name="Dr Espérance Mbuyi", password=PASSWORD, **kwargs):
    return client.post("/api/auth/login", {"name": name, "password": password}, "application/json", **kwargs)


def logout_status(client, token):
    """Logout is the simplest endpoint that needs a login and no model."""
    return client.post("/api/auth/logout", headers={"authorization": f"Bearer {token}"}).status_code


def test_login_gives_a_token_that_works_until_logout(client, account):
    res = login(client, name=" dr esperance  MBUYI ")  # capitals, accents and spaces do not matter
    assert res.status_code == 200
    assert res.json()["account"] == {"name": "Dr Espérance Mbuyi", "role": "doctor"}
    token = res.json()["token"]
    assert not Session.objects.filter(token_hash=token).exists()  # only its hash is stored
    assert logout_status(client, token) == 204
    assert logout_status(client, token) == 401


def test_wrong_password_unknown_and_inactive_accounts_look_the_same(client, account):
    service.create("Fermé", PASSWORD, Role.DOCTOR, by="test")
    Account.objects.filter(username="ferme").update(is_active=False)
    answers = [login(client, password="0000"), login(client, name="Inconnu"), login(client, name="Fermé")]
    assert {(r.status_code, r.json()["detail"]["message"]) for r in answers} == {
        (401, "Nom ou code PIN incorrect.")}


def test_malformed_logins_are_refused(client, account):
    for body in ({}, [], {"name": "x"}, {"name": ["x"], "password": {}}):
        res = client.post("/api/auth/login", body, "application/json")
        assert res.status_code == 400
        assert res.json()["detail"]["message"] == "Indiquez le nom et le code PIN."


def test_password_guessing_is_slowed_down(client, account):
    for i in range(10):
        # A forged address must not escape the limit.
        assert login(client, name=f"Inconnu {i}", headers={"x-forwarded-for": f"10.0.0.{i}"}).status_code == 401
    res = login(client)
    assert res.status_code == 429
    assert "Trop de tentatives" in res.json()["detail"]["message"]


@pytest.mark.parametrize(("method", "path"), [
    ("post", "/api/breast/analyses"), ("get", "/api/breast/demo-cases"),
    ("post", "/api/breast/demo-cases/A/analyses"), ("post", "/api/auth/logout"), ("post", "/api/auth/pin"),
    ("get", "/api/accounts"), ("post", "/api/accounts"), ("patch", "/api/accounts/1"), ("get", "/api/events"),
])
def test_everything_but_health_and_login_needs_a_login(client, account, method, path):
    for headers in ({}, {"authorization": "Bearer faux"}, {"authorization": "Bearer"}, {"authorization": "Bearer é"}):
        res = getattr(client, method)(path, headers=headers)
        assert res.status_code == 401
        assert "onnectez-vous" in res.json()["detail"]["message"]
    assert client.get("/api/health").status_code == 200


def test_an_upload_without_login_is_never_analysed(client, account, monkeypatch):
    monkeypatch.setattr("tala.api.container.use_cases", lambda: pytest.fail("analysed"))
    assert client.post("/api/breast/analyses", {"files": [SimpleUploadedFile("L1.dcm", b"x")]}).status_code == 401


def test_sessions_end_on_expiry_deactivation_and_password_change(client, account):
    token = Session.open(account)
    Session.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert logout_status(client, token) == 401

    token = Session.open(account)
    Account.objects.update(is_active=False)
    assert logout_status(client, token) == 401
    Account.objects.update(is_active=True)

    token = Session.open(account)
    account.set_password("1357")
    account.save()
    assert logout_status(client, token) == 401


def test_create_account_command(client, db, monkeypatch):
    cache.clear()

    def create(name, *pins, administrator=""):
        typed, pins = iter((name, administrator)), iter(pins)
        monkeypatch.setattr("builtins.input", lambda _: next(typed))
        monkeypatch.setattr(create_account, "getpass", lambda _: next(pins))
        call_command("create_account", stdout=io.StringIO())

    create("Dr Espérance Mbuyi", PASSWORD, PASSWORD)
    assert Account.objects.get().username == "dr-esperance-mbuyi"
    assert Account.objects.get().is_administrator
    assert login(client).status_code == 200
    for args in (("DR ESPERANCE MBUYI", PASSWORD, PASSWORD), ("  ", PASSWORD, PASSWORD), ("!?", PASSWORD, PASSWORD),
                 ("Bukavu", "482", "482"), ("Bukavu", "48261", "48261"), ("Bukavu", "48a6", "48a6"),
                 ("Bukavu", PASSWORD, "4827")):
        with pytest.raises(CommandError):
            create(*args)
    create("Dr Kabila", PASSWORD, PASSWORD, administrator="n")
    assert Account.objects.get(name="Dr Kabila").role == Role.DOCTOR


def register(client, name="Dr Espérance Mbuyi", password=PASSWORD):
    return client.post("/api/auth/register", {"name": name, "password": password}, "application/json")


def give_licence(days=365):
    Link.objects.create(pk=1, licence=licence(days), licence_public_key=PUBLIC_KEY)


def test_the_first_account_is_an_administrator_even_without_a_licence(client, db, settings_override):
    cache.clear()
    settings_override(STANDALONE=True)
    for name, pin in (("", PASSWORD), ("!?", PASSWORD), ("Goma", "482"), ("Goma", "48a6")):
        assert register(client, name, pin).status_code == 400
    res = register(client, " Dr Espérance  Mbuyi ")
    assert res.json()["account"] == {"name": "Dr Espérance Mbuyi", "role": "administrator"}
    assert logout_status(client, res.json()["token"]) == 204
    assert login(client).status_code == 200
    event = Event.objects.get(action=Event.Action.CREATED)
    assert (event.who, event.about) == ("Dr Espérance Mbuyi", "Dr Espérance Mbuyi, Administrateur")


def test_without_a_licence_only_the_first_account_can_be_created_this_way(client, db, settings_override):
    cache.clear()
    settings_override(STANDALONE=True)
    assert register(client).status_code == 200
    for days in (None, -1):  # no licence, then an expired one
        if days is not None:
            give_licence(days)
        res = register(client, "Dr Kabila")
        assert res.status_code == 400
        assert "pas de licence" in res.json()["detail"]["message"]
    assert Account.objects.count() == 1


def test_with_a_licence_anyone_creates_a_doctors_account(client, db, settings_override):
    cache.clear()
    settings_override(STANDALONE=True)
    give_licence(days=5)  # ending soon still counts
    assert register(client).json()["account"]["role"] == "administrator"
    res = register(client, "Dr Kabila", "1357")
    assert res.status_code == 200
    assert res.json()["account"] == {"name": "Dr Kabila", "role": "doctor"}
    assert logout_status(client, res.json()["token"]) == 204
    assert register(client, "DR KABILA").status_code == 400  # the name is taken
    assert login(client, "Dr Kabila", "1357").status_code == 200


def test_a_web_page_cannot_create_an_account(client, db, settings_override):
    """A page may post a form to 127.0.0.1 without asking, but not JSON."""
    cache.clear()
    settings_override(STANDALONE=True)
    res = client.post("/api/auth/register", {"name": "Goma", "password": PASSWORD})  # multipart
    assert res.status_code == 415
    assert not Account.objects.exists()


def test_a_shared_server_never_lets_anyone_create_an_account(client, db):
    cache.clear()
    assert register(client).status_code == 404
    assert not Account.objects.exists()


def test_an_account_is_locked_after_five_wrong_pins(client, account):
    for _ in range(4):
        assert login(client, password="0000").status_code == 401
    assert login(client).status_code == 200  # the count starts again
    cache.clear()
    for status in (401, 401, 401, 401, 429):
        assert login(client, password="0000").status_code == status
    refused = login(client)  # even with the right PIN
    assert refused.status_code == 429
    assert "bloqué 15 minutes" in refused.json()["detail"]["message"]
    Account.objects.update(locked_until=timezone.now() - timedelta(seconds=1))
    assert login(client).status_code == 200


def signed_in(account, **kwargs):
    return Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {Session.open(account)}"}, **kwargs)


@pytest.fixture
def administrator(account):
    return service.create("Chef", PASSWORD, Role.ADMINISTRATOR, by="test")


def test_only_administrators_manage_accounts_and_read_the_log(account):
    doctor = signed_in(account)
    body = {"name": "Intrus", "password": PASSWORD, "role": "administrator"}
    for res in (doctor.get("/api/accounts"), doctor.get("/api/events"),
                doctor.post("/api/accounts", body, "application/json"),
                doctor.patch(f"/api/accounts/{account.pk}", {"role": "administrator"}, "application/json")):
        assert res.status_code == 403
        assert res.json()["detail"]["message"] == "Seul un administrateur peut le faire."
    assert Account.objects.get().role == Role.DOCTOR


def test_an_administrator_manages_accounts(client, account, administrator):
    chef = signed_in(administrator)

    def change(target, **body):
        return chef.patch(f"/api/accounts/{target.pk}", body, "application/json")

    res = chef.post("/api/accounts", {"name": " Dr  Kabila ", "password": "1357", "role": "doctor"}, "application/json")
    assert res.status_code == 201
    assert [a["name"] for a in chef.get("/api/accounts").json()] == ["Chef", "Dr Espérance Mbuyi", "Dr Kabila"]
    for body in ({"name": "DR KABILA", "password": "1357", "role": "doctor"},
                 {"name": "X", "password": "135", "role": "doctor"}, {"name": "X", "password": "1357", "role": "roi"}):
        assert chef.post("/api/accounts", body, "application/json").status_code == 400

    token = Session.open(account)
    assert change(account, active=False).json()["active"] is False
    assert logout_status(client, token) == 401
    assert login(client).status_code == 401
    assert change(account, active=True, role="administrator", password="1111").status_code == 200
    assert login(client, password="1111").json()["account"]["role"] == "administrator"
    assert change(account, role="doctor", password="11").status_code == 400
    assert Account.objects.get(pk=account.pk).role == Role.ADMINISTRATOR  # all the changes, or none
    assert chef.patch("/api/accounts/999999", {}, "application/json").status_code == 404


def test_a_new_pin_unlocks_the_account(client, account, administrator):
    Account.objects.filter(pk=account.pk).update(locked_until=timezone.now() + timedelta(minutes=5))
    chef = signed_in(administrator)
    assert [a["locked"] for a in chef.get("/api/accounts").json()] == [False, True]
    chef.patch(f"/api/accounts/{account.pk}", {"password": "1111"}, "application/json")
    assert login(client, password="1111").status_code == 200


def test_there_is_always_an_administrator(account, administrator):
    chef = signed_in(administrator)
    for body in ({"role": "doctor"}, {"active": False}):
        res = chef.patch(f"/api/accounts/{administrator.pk}", body, "application/json")
        assert res.status_code == 400
        assert "seul administrateur" in res.json()["detail"]["message"]


def test_changing_ones_own_pin(client, account):
    here, elsewhere = signed_in(account), signed_in(account)

    def change(current, new):
        return here.post("/api/auth/pin", {"current": current, "new": new}, "application/json")

    assert change("0000", "1111").status_code == 400  # not 401: still signed in
    assert change(PASSWORD, "11").status_code == 400
    assert change(PASSWORD, "1111").status_code == 204
    assert elsewhere.post("/api/auth/logout").status_code == 401
    assert here.post("/api/auth/logout").status_code == 204
    assert login(client, password="1111").status_code == 200


def test_the_log_says_who_did_what_and_from_where(client, account, administrator):
    Event.objects.all().delete()
    login(client, password="0000", REMOTE_ADDR="192.168.1.31")
    token = login(client, REMOTE_ADDR="192.168.1.31").json()["token"]
    logout_status(client, token)
    chef = signed_in(administrator)
    chef.patch(f"/api/accounts/{account.pk}", {"role": "administrator"}, "application/json")
    events = [(e["who"], e["action"], e["about"], e["computer"]) for e in chef.get("/api/events").json()]
    assert events == [
        ("Chef", "Rôle changé", "Dr Espérance Mbuyi : Administrateur", ""),
        ("Dr Espérance Mbuyi", "Déconnexion", "", ""),
        ("Dr Espérance Mbuyi", "Connexion", "", "192.168.1.31"),
        ("Dr Espérance Mbuyi", "Connexion refusée", "", "192.168.1.31"),
    ]
