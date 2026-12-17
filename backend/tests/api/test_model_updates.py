"""A new model, from its signature to the next start: on a computer alone, and through a real hospital server."""
import base64
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core.cache import cache
from django.test import Client

from tala.accounts.models import Event, Role
from tala.central import service as central
from tala.central.models import Link
from tala.hospital_link import service as hospital_link
from tala.hospital_server.identity import server_code
from tala.updates import installed_model, service, store
from tala.updates.installed_model import Models
from tala.updates.manifest import MODEL, NotAnUpdate, read
from tala.updates.receiver import Receiver
from tests.api.test_hospital_server import ADMINISTRATOR, DOCTOR, Server, create
from tests.api.test_updates import as_client, post
from tests.unit.test_installed_model import package, zipped
from tests.unit.test_update_files import KEY, PUBLIC, entry, signed

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packaging"))
import build_model  # noqa: E402
import sign_release  # noqa: E402

EVALUATION = {"sensitivity": 0.55, "specificity": 0.9, "breasts": 350, "patients": "patientes de Goma",
              "african_patients": True}


def signed_model(content, version="1.1.0", key=KEY, **more):
    fields = {"version": version, "notes": "Plus sensible", "model_format": 1, "evaluation": EVALUATION,
              "files": {"model": entry(content, f"tala-model-{version}.zip")}, **more}

    def encode(data):
        return base64.urlsafe_b64encode(data).decode().rstrip("=")

    text = f"TALAM1.{encode(json.dumps(fields).encode())}"
    return f"{text}.{encode(key.sign(text.encode()))}"


@pytest.fixture
def new(tmp_path):
    return zipped(tmp_path).read_bytes()


@pytest.fixture
def models(db, settings_override, tmp_path, monkeypatch):
    """This computer, where model 1.0.0 is in use."""
    cache.clear()
    models = Models(tmp_path / "models")
    models.choose(package(tmp_path / "app"))
    settings_override(STANDALONE=True, UPDATE_PUBLIC_KEY=PUBLIC, UPDATES_DIR=tmp_path / "updates",
                      MODEL_VERSION="1.0.0", MODELS_DIR=tmp_path / "models")
    monkeypatch.setattr(service, "receiver", Receiver())
    monkeypatch.setattr(service, "this_system", lambda: "windows")
    return models


def allow(client, what):
    return client.post("/api/updates/approval", {"what": what}, "application/json")


def test_a_model_is_only_used_once_an_administrator_saw_its_figures_and_allowed_it(models, new):
    chef, doctor = as_client("Chef", Role.ADMINISTRATOR), as_client("Dr Mbuyi", Role.DOCTOR)
    assert "model" not in chef.get("/api/updates").json()
    service.announce(signed(files={"windows": entry()}))
    service.announce(signed_model(new))
    state = chef.get("/api/updates").json()["model"]
    assert (state["available"]["version"], state["evaluation"], state["approved"]) == ("1.1.0", EVALUATION, False)
    assert "manifest" not in state
    assert allow(doctor, "model").status_code == 403
    assert allow(chef, "x").status_code == 400
    assert allow(chef, "app").json()["model"]["approved"] is False  # allowing the app does not allow the model
    with pytest.raises(service.UpdateProblem, match="autoriser"):
        service.receive("model", lambda start: pytest.fail("downloaded"))
    assert allow(chef, "model").json()["model"]["approved"] is True
    assert Event.objects.latest("pk").about == "Modèle 1.1.0"

    service.receive("model", lambda start: [new[start:]])
    state = doctor.get("/api/updates").json()
    assert (state["model"]["installable"], state["installable"]) == (True, False)
    assert models.waiting == "1.1.0"
    service._download_what_is_missing(lambda version, system: pytest.fail("again") if system == "model" else "")


def test_a_computer_that_could_not_start_a_model_says_so_and_does_not_take_it_again(models, new):
    chef = as_client("Chef", Role.ADMINISTRATOR)
    service.announce(signed_model(new))
    allow(chef, "model")
    service.receive("model", lambda start: [new[start:]])
    models.refuse("1.1.0")
    state = chef.get("/api/updates").json()["model"]
    assert state["available"] is None and "Le modèle 1.0.0 est toujours utilisé" in state["problem"]
    service.announce(signed_model(new))  # TALA Central says it again every quarter of an hour
    assert chef.get("/api/updates").json()["model"]["available"] is None
    service.announce(signed_model(new, "1.1.1"))
    assert chef.get("/api/updates").json()["model"]["available"]["version"] == "1.1.1"


def test_a_file_that_is_not_a_model_is_said_and_never_used(models):
    service.announce(signed_model(b"not a zip"))
    service.approve("Chef", kind=MODEL)
    service.receive("model", lambda start: [b"not a zip"[start:]])
    assert "abîmé" in service.state("model")["problem"]
    assert models.waiting == ""


def test_a_model_for_a_newer_app_waits_for_that_app(models, new):
    service.announce(signed_model(new, model_format=installed_model.FORMAT + 1))
    assert service.state("model")["available"] is None


@pytest.mark.parametrize("changes", [{"evaluation": None}, {"evaluation": {**EVALUATION, "sensitivity": 5}},
                                     {"files": {"windows": entry()}}])
def test_a_model_without_its_evaluation_is_refused(new, changes):
    with pytest.raises(NotAnUpdate):
        read(signed_model(new, **changes), PUBLIC)
    with pytest.raises(NotAnUpdate):
        read(signed_model(new, key=Ed25519PrivateKey.generate()), PUBLIC)


def test_the_installer_without_a_model_is_only_for_those_who_have_one_that_fits(models, settings_override):
    files = {"windows": entry(name="Setup.exe"), "windows-app": entry(b"light", "Update.exe")}

    def chosen(version, **more):
        text = signed(version, files=files)
        if more:
            content = json.loads(base64.urlsafe_b64decode(text.split(".")[1] + "=="))
            body = base64.urlsafe_b64encode(json.dumps({**content, **more}).encode()).decode().rstrip("=")
            signature = base64.urlsafe_b64encode(KEY.sign(f"TALAU1.{body}".encode())).decode().rstrip("=")
            text = f"TALAU1.{body}.{signature}"
        manifest = service.announce(text)
        system = next(s for s in service.systems_here() if service.state(s)["available"])
        return manifest.files[system].name

    assert chosen("9.1.0", model_format=1) == "Update.exe"
    assert chosen("9.2.0", model_format=2) == "Setup.exe"  # this app needs another kind of model
    assert chosen("9.3.0") == "Setup.exe"
    settings_override(MODEL_VERSION="", MODELS_DIR=None)
    assert chosen("9.4.0", model_format=1) == "Setup.exe"


def test_the_files_of_the_app_and_of_the_model_do_not_delete_each_other(models, new, tmp_path):
    app, model = service.announce(signed()), service.announce(signed_model(new))
    for manifest in (app, model):
        (tmp_path / "updates" / manifest.folder).mkdir(parents=True)
    (tmp_path / "updates" / "model-0.9.0").mkdir()
    store.keep_only(model, MODEL)
    store.keep_only(app)
    assert sorted(p.name for p in (tmp_path / "updates").iterdir()) == ["9.1.0", "model-1.1.0"]


def test_tala_central_announces_both(models, new):
    body = {"hospital": "HGR Goma", "licence": "", "images_allowed": False, "release": None,
            "model": {"version": "1.1.0", "notes": "", "manifest": signed_model(new)}}
    central.take_answer(Link.get(), body)
    assert service.state("model")["available"]["version"] == "1.1.0"


def test_computers_get_the_model_from_their_hospital_server(models, new, tmp_path, tmp_path_factory, settings_override,
                                                            monkeypatch):
    stick = tmp_path / "usb"
    stick.mkdir()
    (stick / "tala-model-1.1.0.talaupdate").write_text(signed_model(new))
    (stick / "tala-model-1.1.0.zip").write_bytes(new)
    monkeypatch.setitem(os.environ, "TALA_UPDATE_PUBLIC_KEY", PUBLIC)
    server = Server(tmp_path_factory.mktemp("hospital-server"))
    server.start()
    try:
        server.menu(*create("Chef", ADMINISTRATOR), *create("Dr Mbuyi", DOCTOR))
        settings_override(HOSPITAL_SERVER=server.address, HOSPITAL_SERVER_CODE=server_code(server.folder))
        monkeypatch.setattr(hospital_link, "logins", hospital_link.Logins())
        token = Client(headers={"host": "127.0.0.1"}).post(
            "/api/auth/login", {"name": "Dr Mbuyi", "password": "4826"}, "application/json").json()["token"]
        doctor = Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"})

        shown = server.menu("9", str(stick), "non")
        assert "Modèle 1.1.0 copié." in shown and "il signale 55% des cancers" in shown
        assert doctor.get("/api/updates").json()["model"]["approved"] is False
        post(doctor, "preparation")
        assert models.waiting == ""

        server.menu("9", "OUI")
        assert "(Modèle 1.1.0)" in re.sub(r"Modèle 1\.1\.0, [^)]*", "Modèle 1.1.0", server.menu("6"))
        post(doctor, "preparation")
        deadline = time.time() + 30
        while not doctor.get("/api/updates").json()["model"]["installable"]:
            assert time.time() < deadline
            time.sleep(0.1)
        assert models.waiting == "1.1.0"
    finally:
        server.stop()


def test_the_signing_tool_only_signs_a_model_that_a_computer_can_use(tmp_path, monkeypatch, capsys):
    public, key, folder = tmp_path / "update_key.txt", tmp_path / "tala.key", tmp_path / "models"
    public.touch()
    monkeypatch.setattr(sign_release, "PUBLIC_KEY", public)
    sign_release.make_key(key)
    weights = tmp_path / "weights"
    for task in ("cancer", "mass", "calcification"):
        (weights / task).mkdir(parents=True)
        (weights / task / "a.pth").write_bytes(task.encode())
    monkeypatch.setattr(build_model, "REPO", tmp_path)
    (tmp_path / "third_party" / "Mammo-CLIP").mkdir(parents=True)
    (tmp_path / "third_party" / "Mammo-CLIP" / "LICENSE.txt").write_text("CC BY-NC-SA 4.0")
    build_model.pack(build_model.build(folder / "made", "1.1.0", weights=weights, patients="patientes de Goma",
                                       african=True))
    made = sign_release.sign_model(key, "1.1.0", folder, "Plus sensible")
    manifest = read(made.read_text(), public.read_text().strip())
    assert (manifest.kind, manifest.version, manifest.evaluation.patients) == (MODEL, "1.1.0", "patientes de Goma")
    assert manifest.evaluation.african_patients and manifest.evaluation.breasts == 2601
    Models(tmp_path / "there").install(folder / manifest.files["model"].name, "1.1.0")

    (folder / "tala-model-1.2.0.zip").write_bytes((folder / "tala-model-1.1.0.zip").read_bytes())
    with pytest.raises(SystemExit, match="cannot be used"):
        sign_release.sign_model(key, "1.2.0", folder, "")
