"""A study of TALA Central at the hospital (#36): every exam of its dates, with its confirmed outcome."""
from datetime import date, timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from tala.accounts import service as accounts
from tala.accounts.models import Event, Role, Session
from tala.api import container
from tala.api.container import UseCases
from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase
from tala.central import service as central
from tala.central.models import Link, Outgoing
from tala.exams.models import Exam
from tala.updates import service as updates
from tests.fakes import FakeCatalog, FakeDecoder, FakeDetector, policy

TODAY = date.today()


def study(start=TODAY - timedelta(days=10), end=TODAY + timedelta(days=10)):
    return {"id": "etude-1", "name": "Pilote Goma", "start": start.isoformat(), "end": end.isoformat(),
            "follow_up_months": 12}


@pytest.fixture
def clients(monkeypatch, db):
    detector = FakeDetector()
    detector.scores = {"L1#12.dcm": 0.9, "R1#12.dcm": 0.1}
    analyze = AnalyzeMammograms(FakeDecoder(), detector, policy(0.5))
    use_cases = UseCases(analyze, RunDemoCase(FakeCatalog(), analyze))
    monkeypatch.setattr(container, "use_cases", lambda: use_cases)
    link = Link.get()
    link.address, link.key = "https://central.tala.cd", "cle"
    link.save()
    central.take_answer(Link.get(), {"hospital": "HGR Goma", "licence": "", "images_allowed": False, "release": None,
                                     "study": study()})

    def client(name, role):
        token = Session.open(accounts.create(name, "4826", role, by="test"))
        return Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"})

    return client("Dr Kabila", Role.DOCTOR), client("Chef", Role.ADMINISTRATOR)


def analyse(client, *names):
    return client.post("/api/breast/analyses", {"files": [SimpleUploadedFile(n, b"x") for n in names]}).json()["exam"]


def outcome(client, exam, given):
    return client.put(f"/api/breast/exams/{exam}/outcome", given, "application/json")


def test_every_exam_of_the_study_waits_for_its_outcome(clients):
    doctor, _ = clients
    exam = analyse(doctor, "L1#12.dcm", "R1#12.dcm")
    listed = doctor.get("/api/breast/exams", {"missing": "1"}).json()
    assert [e["id"] for e in listed["exams"]] == [exam]
    assert listed["study"] == {**study(), "exams": 1, "missing": 1, "excluded": 0}

    assert outcome(doctor, exam, {"breasts": {"L": "cancer"}}).status_code == 400  # the right breast too
    assert outcome(doctor, exam, {"breasts": {"L": "cancer", "R": "peut-être"}}).status_code == 400
    assert outcome(doctor, exam, {"breasts": {"L": "cancer", "R": "no_cancer_followup"}}).json() == {
        "outcome": {"breasts": {"L": "cancer", "R": "no_cancer_followup"}}}
    assert doctor.get("/api/breast/exams", {"missing": "1"}).json()["exams"] == []
    assert Event.objects.latest("pk").action == "outcome_recorded"

    sent = Outgoing.objects.get(kind="outcome")
    assert sent.data == {"exam": exam, "study": "etude-1", "breasts": {"L": "cancer", "R": "no_cancer_followup"}}
    assert "Mbuyi" not in str(Outgoing.objects.values_list("data", flat=True))


def test_an_exam_left_out_needs_a_reason(clients):
    doctor, _ = clients
    exam = analyse(doctor, "L1#12.dcm")
    assert outcome(doctor, exam, {"excluded": "  "}).status_code == 400
    assert outcome(doctor, exam, {"excluded": "Patiente perdue de vue"}).status_code == 200
    assert doctor.get("/api/breast/exams").json()["study"]["excluded"] == 1


def test_exams_outside_its_dates_and_after_it_closed_are_not_part_of_it(clients):
    doctor, _ = clients
    central.take_answer(Link.get(), {"hospital": "HGR Goma", "licence": "", "images_allowed": False, "release": None,
                                     "study": study(end=TODAY - timedelta(days=1))})
    exam = analyse(doctor, "L1#12.dcm")
    assert Exam.objects.get(pk=exam).study == ""
    assert outcome(doctor, exam, {"excluded": "x"}).status_code == 400
    central.take_answer(Link.get(), {"hospital": "HGR Goma", "licence": "", "images_allowed": False, "release": None})
    assert doctor.get("/api/breast/exams").json()["study"] is None  # closed by the team


def test_the_model_cannot_change_during_a_study(clients, monkeypatch):
    _, chef = clients
    monkeypatch.setattr(updates, "approve", lambda *a, **k: pytest.fail("allowed"))
    refused = chef.post("/api/updates/approval", {"what": "model"}, "application/json")
    assert refused.status_code == 400 and "Pilote Goma" in refused.json()["detail"]["message"]
