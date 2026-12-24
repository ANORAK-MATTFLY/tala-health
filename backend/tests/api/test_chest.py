"""The chest CT scan over HTTP, with and without the queue."""
import fakeredis
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from tala.accounts import service
from tala.accounts.models import Event, Role, Session
from tala.api import container, queue
from tala.chest.application.assess import AssessChestScan
from tala.chest.infrastructure.dicom import DicomSliceReader
from tala.exams.models import Exam
from tests.chest import FakeRiskModel, dicom

SCAN = [(f"MBUYI{n}.dcm", dicom(n)) for n in range(120)]  # more files than Django accepts by default


@pytest.fixture(params=["direct", "queue"])
def client(request, monkeypatch, db, settings_override):
    use_case = AssessChestScan(DicomSliceReader(), FakeRiskModel())
    monkeypatch.setattr(container, "chest", lambda: use_case)
    monkeypatch.setattr(container, "chest_is_installed", lambda settings: True)
    redis = fakeredis.FakeRedis()
    monkeypatch.setattr(queue, "connection", lambda: redis)
    monkeypatch.setitem(queue.app.conf, "task_always_eager", True)
    settings_override(REDIS_URL="redis://queue.invalid" if request.param == "queue" else None)
    token = Session.open(service.create("HGR Kinshasa", "4826", Role.DOCTOR, by="test"))
    yield Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"}, raise_request_exception=False)
    assert redis.keys() == []


def send(client, files):
    return client.post("/api/chest/analyses", {"files": [SimpleUploadedFile(n, data) for n, data in files]})


def test_gives_the_risk_for_each_year(client):
    res = send(client, [*SCAN, ("DICOMDIR", b"x")])
    assert res.status_code == 200
    body = res.json()
    assert body["risks"] == [{"years": year, "risk": year / 100} for year in range(1, 7)]
    assert body["slices"] == 120
    assert body["patient"] == {"name": "MBUYI Espérance", "number": "12", "birth_date": "1960-03-02",
                               "study_date": "2026-12-24"}
    assert body["problems"] == [{"name": "DICOMDIR", "problem": "Ce n'est pas un fichier DICOM lisible."}]
    assert (body["model"], body["population"]) == ("fake", "personne")
    logged = Event.objects.latest("pk")
    assert (logged.action, logged.about) == ("analysed", "Scanner du thorax, 120 coupes")  # not the patient
    assert not Exam.objects.exists()  # the history only knows breasts


def test_says_why_a_scan_is_refused(client):
    res = send(client, [*SCAN[:5], ("a.txt", b"x")])
    assert res.status_code == 422
    assert "tout le thorax" in res.json()["detail"]["message"]
    assert res.json()["detail"]["files"][0]["name"] == "a.txt"
    assert client.post("/api/chest/analyses").status_code == 422
    assert not Event.objects.filter(action="analysed").exists()


def test_needs_a_login(client):
    assert Client(headers={"host": "127.0.0.1"}).post("/api/chest/analyses").status_code == 401


def test_says_so_at_once_when_the_model_is_not_installed(db, monkeypatch, settings_override, tmp_path):
    monkeypatch.setenv("TALA_ARTIFACTS_DIR", str(tmp_path))
    monkeypatch.setattr(queue, "_submit", lambda *_: pytest.fail("waited for a worker"))
    token = Session.open(service.create("HGR Kinshasa", "4826", Role.DOCTOR, by="test"))
    signed_in = Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"})
    for redis in (None, "redis://queue.invalid"):
        settings_override(REDIS_URL=redis)
        res = send(signed_in, SCAN[:1])
        assert res.status_code == 503
        assert "pas installée" in res.json()["detail"]["message"]


def test_the_app_can_ask_whether_it_is_installed(client, monkeypatch):
    assert client.get("/api/chest").json() == {"installed": True}
    monkeypatch.setattr(container, "chest_is_installed", lambda settings: False)
    assert client.get("/api/chest").json() == {"installed": False}
    assert Client(headers={"host": "127.0.0.1"}).get("/api/chest").status_code == 401


def test_mammograms_do_not_wait_behind_a_scan():
    route = queue.app.amqp.router.route
    assert route({}, "tala.assess_chest")["queue"].name == queue.CHEST_QUEUE
    assert route({}, "tala.analyse")["queue"].name != queue.CHEST_QUEUE
