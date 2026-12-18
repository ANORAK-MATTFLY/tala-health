import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from tala.accounts import service
from tala.accounts.models import Event, Role, Session
from tala.api import container
from tala.api.container import UseCases
from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase, inspect
from tests.fakes import FakeCatalog, FakeDecoder, FakeDetector, policy


@pytest.fixture
def client(monkeypatch, db):
    detector = FakeDetector()
    detector.scores = {"L1.dcm": 0.9, "L2.dcm": 0.7}
    analyze = AnalyzeMammograms(FakeDecoder(), detector, policy(0.5))
    use_cases = UseCases(analyze, RunDemoCase(FakeCatalog(), analyze))
    monkeypatch.setattr(container, "use_cases", lambda: use_cases)
    token = Session.open(service.create("HGR Kinshasa", "4826", Role.DOCTOR, by="test"))
    return Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"}, raise_request_exception=False)


def upload(client, *names, data=b"x", **fields):
    return client.post("/api/breast/analyses", {"files": [SimpleUploadedFile(n, data) for n in names], **fields})


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_analysis_returns_views_verdicts_and_evaluation(client):
    res = upload(client, "L1.dcm", "L2.dcm")
    assert res.status_code == 200
    body = res.json()
    assert [r["cancer"] for r in body["results"]] == [0.9, 0.7]
    assert body["breasts"] == [{"side": "L", "views": 2, "score": pytest.approx(0.8), "flagged": True,
                                "outcome": "suspicious",
                                "names": ["L1.dcm", "L2.dcm"], "cancer_rate_in_study": None}]
    assert body["evaluation"]["threshold"] == 0.5
    assert body["results"][0]["overlay"].startswith("data:image/png;base64,")
    logged = Event.objects.latest("pk")  # never the names of the files, which may name the patient
    assert (logged.action, logged.who) == ("analysed", "HGR Kinshasa")
    assert logged.about == f"2 images, examen {body['exam'][:8].upper()}"


def test_unreadable_upload_gives_a_422_with_reasons(client):
    res = upload(client, "bad.txt")
    assert res.status_code == 422
    assert res.json()["detail"]["files"] == [{"name": "bad.txt", "problem": "illisible"}]


def test_demo_cases(client):
    assert [c["id"] for c in client.get("/api/breast/demo-cases").json()] == ["A"]
    body = client.post("/api/breast/demo-cases/A/analyses").json()
    assert body["case"]["truth"]["label"] == "Malignant"
    assert client.post("/api/breast/demo-cases/Z/analyses").status_code == 404


def test_refuses_no_file_and_too_many_files(client):
    for res in (client.post("/api/breast/analyses"), upload(client, *[f"L{i}.dcm" for i in range(5)])):
        assert res.status_code == 422
        assert "image" in res.json()["detail"]["message"]


def test_refuses_files_and_requests_that_are_too_large(client, settings_override):
    settings_override(MAX_FILE_BYTES=10)
    res = upload(client, "L1.dcm", data=b"x" * 11)
    assert (res.status_code, res.json()["detail"]["message"]) == (413, "L1.dcm dépasse 150 Mo.")
    settings_override(MAX_REQUEST_BYTES=10)
    assert upload(client, "L1.dcm").status_code == 413


def test_large_uploads_never_touch_the_disk(client, monkeypatch):
    def no_temporary_file(*args, **kwargs):
        raise AssertionError("wrote an upload to disk")

    monkeypatch.setattr("django.core.files.uploadedfile.TemporaryUploadedFile.__init__", no_temporary_file)
    assert upload(client, "L1.dcm", data=b"x" * 5_000_000).status_code == 200


def test_every_error_is_json_with_a_message(client, monkeypatch):
    def broken():
        raise RuntimeError("secret detail")

    assert client.get("/api/nope").status_code == 404
    assert client.get("/api/breast/analyses").status_code == 405
    monkeypatch.setattr(container, "use_cases", broken)
    failed = client.get("/api/breast/demo-cases")
    assert failed.status_code == 500
    assert "secret" not in failed.content.decode()
    for res in (client.get("/api/nope"), client.get("/api/breast/analyses"), failed):
        assert json.loads(res.content)["detail"]["message"]


def test_refuses_unknown_host_names(client):
    res = client.get("/api/health", headers={"host": "evil.example"})
    assert res.status_code == 400
    assert "TALA_ALLOWED_HOSTS" in res.json()["detail"]["message"]


def test_asks_for_the_breast_and_view_then_accepts_them(client):
    res = upload(client, "L1.dcm", "a.png")
    assert res.status_code == 422
    [needed] = res.json()["detail"]["labels_needed"]
    assert needed.pop("preview").startswith("data:image/png;base64,")
    assert needed == {"position": 1, "name": "a.png", "side": ""}
    res = upload(client, "L1.dcm", "a.png", labels=json.dumps({"1": {"side": "R", "view": "CC"}}))
    assert [(b["side"], b["outcome"]) for b in res.json()["breasts"]] == [("L", "suspicious"), ("R", "incomplete")]
    for wrong in ("x", "[]", '{"1": {"side": "X", "view": "CC"}}', '{"1": "R"}'):
        assert upload(client, "a.png", labels=wrong).status_code == 400


@pytest.fixture
def inspected(client, monkeypatch):
    monkeypatch.setattr(container, "inspect_images", lambda uploads: inspect(FakeDecoder(), uploads))
    monkeypatch.setattr(container, "use_cases", lambda: pytest.fail("the model is not needed"))
    return client


def views(client, *names):
    return client.post("/api/breast/views", {"files": [SimpleUploadedFile(n, b"x") for n in names]})


def test_each_file_says_what_it_shows_before_any_analysis(inspected):
    res = views(inspected, "R1.dcm", "LMLO.dcm", "photo.png", "bad.dcm")
    assert res.status_code == 200
    shown = [{k: v for k, v in i.items() if k != "preview"} for i in res.json()]
    assert shown == [
        {"name": "R1.dcm", "side": "R", "view": "CC", "kind": "dicom", "problem": ""},
        {"name": "LMLO.dcm", "side": "L", "view": "MLO", "kind": "dicom", "problem": ""},
        {"name": "photo.png", "side": "", "view": "", "kind": "image", "problem": ""},
        {"name": "bad.dcm", "side": "", "view": "", "kind": "", "problem": "illisible"},
    ]
    assert [bool(i["preview"].startswith("data:image/png;base64,")) for i in res.json()] == [True, True, True, False]
    assert not Event.objects.filter(action=Event.Action.ANALYSED).exists()


def test_reading_the_views_needs_a_login_and_at_most_four_files(inspected):
    assert views(inspected).status_code == 422
    assert views(inspected, *[f"R{i}.dcm" for i in range(5)]).status_code == 422
    assert views(Client(headers={"host": "127.0.0.1"}), "R1.dcm").status_code == 401
