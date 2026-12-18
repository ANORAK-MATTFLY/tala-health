"""The history of exams on a computer."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from tala.accounts import service as accounts
from tala.accounts.models import Event, Role, Session
from tala.api import container
from tala.api.container import UseCases
from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase
from tala.central.models import Link, Outgoing
from tala.exams import protection
from tala.exams import service as exams
from tala.exams.models import Exam, ResultsNeverChange
from tests.fakes import FakeCatalog, FakeDecoder, FakeDetector, policy


@pytest.fixture
def clients(monkeypatch, db):
    detector = FakeDetector()
    detector.scores = {"L1#12.dcm": 0.9, "L2#12.dcm": 0.7}
    analyze = AnalyzeMammograms(FakeDecoder(), detector, policy(0.5))
    use_cases = UseCases(analyze, RunDemoCase(FakeCatalog(), analyze))
    monkeypatch.setattr(container, "use_cases", lambda: use_cases)

    def client(name, role):
        token = Session.open(accounts.create(name, "4826", role, by="test"))
        return Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"})

    return client("Dr Kabila", Role.DOCTOR), client("Chef", Role.ADMINISTRATOR)


def analyse(client, *names):
    return client.post("/api/breast/analyses", {"files": [SimpleUploadedFile(n, b"x") for n in names]}).json()


def test_each_analysis_is_kept_with_its_patient_and_found_again(clients):
    doctor, chef = clients
    first = analyse(doctor, "L1#12.dcm", "L2#12.dcm")
    assert (first["saved"], first["patient"]["number"]) == (True, "12")
    analyse(doctor, "R1#13.dcm")
    analyse(doctor, "R2.dcm")  # a file that does not name her
    assert Exam.objects.count() == 3

    listed = chef.get("/api/breast/exams").json()
    assert [e["patient"]["number"] for e in listed["exams"]] == ["", "13", "12"]  # newest first
    assert listed["exams"][2]["breasts"] == [{"side": "L", "outcome": "suspicious"}]
    assert listed["exams"][2]["analysed_by"] == "Dr Kabila"
    for words, found in (("esperance MBUYI 12", ["12"]), ("13", ["13"]), ("Kabila", [])):
        assert [e["patient"]["number"] for e in chef.get("/api/breast/exams", {"q": words}).json()["exams"]] == found


def test_an_exam_opens_as_it_was_and_the_opening_is_logged(clients):
    doctor, chef = clients
    exam = analyse(doctor, "L1#12.dcm", "L2#12.dcm")["exam"]
    opened = chef.get(f"/api/breast/exams/{exam}").json()
    assert opened["breasts"][0]["score"] == pytest.approx(0.8)
    assert [v["name"] for v in opened["views"]] == ["L1#12.dcm", "L2#12.dcm"]
    assert "image" not in opened["views"][0] and "overlay" not in opened["views"][0]  # images are never kept
    assert opened["evaluation"]["threshold"] == 0.5
    logged = Event.objects.latest("pk")
    assert (logged.action, logged.who, logged.about) == ("exam_opened", "Chef", f"Examen {exam[:8].upper()}")
    assert "Mbuyi" not in "".join(Event.objects.values_list("about", flat=True))
    assert chef.get("/api/breast/exams/inconnu").status_code == 404


def test_a_result_never_changes_but_the_patient_can_be_named(clients):
    doctor, _ = clients
    exam = analyse(doctor, "L1.dcm")["exam"]  # a file that does not name her
    changed = doctor.patch(f"/api/breast/exams/{exam}", {"patient": {"name": "Kabila Marie", "number": "77"}},
                           "application/json")
    assert changed.json()["patient"]["name"] == "Kabila Marie"
    assert Event.objects.latest("pk").action == "patient_changed"
    assert doctor.patch(f"/api/breast/exams/{exam}", {"patient": {"birth_date": "02/03/1971"}},
                        "application/json").status_code == 400
    stored = Exam.objects.get(pk=exam)
    stored.threshold = 0.1
    with pytest.raises(ResultsNeverChange):
        stored.save()


def test_only_administrators_delete_and_it_is_logged(clients):
    doctor, chef = clients
    exam = analyse(doctor, "L1#12.dcm")["exam"]
    old = analyse(doctor, "L1#13.dcm")["exam"]
    Exam.objects.filter(pk=old).update(at="2020-01-01T00:00:00Z")
    assert doctor.delete(f"/api/breast/exams/{exam}").status_code == 403
    assert doctor.post("/api/breast/exams/deletion", {"before": "2021-01-01"}, "application/json").status_code == 403
    deleted = chef.post("/api/breast/exams/deletion", {"before": "2021-01-01"}, "application/json")
    assert deleted.json() == {"deleted": 1}
    assert Event.objects.latest("pk").about == "1 examens avant le 01/01/2021"
    assert chef.delete(f"/api/breast/exams/{exam}").status_code == 204
    assert Event.objects.latest("pk").action == "exam_deleted"
    assert Exam.objects.count() == 0


def test_nothing_that_names_her_is_kept_in_clear_or_goes_to_tala_central(clients):
    doctor, _ = clients
    Link.objects.create(pk=1, address="https://central.tala.cd", key="cle")
    analyse(doctor, "L1#12.dcm", "L2#12.dcm")
    stored = Exam.objects.get()
    clear = f"{stored.summary}{stored.analysed_by}{stored.model}".encode() + bytes(stored.sealed_result) + bytes(
        stored.sealed_patient)
    assert b"Mbuyi" not in clear and b"#12" not in clear and b"1971" not in clear
    sent = Outgoing.objects.get(kind="exam")
    assert sent.data["exam"] == stored.id
    assert "Mbuyi" not in str(sent.data) and "patient" not in sent.data


def test_demo_cases_are_not_kept(clients):
    doctor, _ = clients
    doctor.post("/api/breast/demo-cases/A/analyses")
    assert Exam.objects.count() == 0


def test_without_its_key_the_history_says_so_and_analyses_still_work(clients, settings_override, tmp_path):
    doctor, _ = clients
    analyse(doctor, "L1#12.dcm")
    protection._boxes.clear()
    settings_override(EXAMS_KEY=tmp_path / "lost.key")
    answer = analyse(doctor, "L1#13.dcm")
    assert (answer["saved"], answer["breasts"][0]["flagged"]) == (False, False)
    refused = doctor.get("/api/breast/exams")
    assert refused.status_code == 503 and "Rien n'a été effacé" in refused.json()["detail"]["message"]
    assert Exam.objects.count() == 1


def test_an_exam_deleted_for_good_is_not_taken_back_from_a_computer(clients, settings_override):
    doctor, chef = clients
    exam = analyse(doctor, "L1#12.dcm")["exam"]
    sent = exams.as_sent(Exam.objects.get(), exams._box())
    assert chef.delete(f"/api/breast/exams/{exam}").status_code == 204
    settings_override(IS_HOSPITAL_SERVER=True)
    exams.received([sent], "192.168.1.20")  # a computer that had not heard of the deletion yet
    assert not Exam.objects.exists()
    assert exams.forgotten_after(0) == [{"id": exams.forgotten_after(0)[0]["id"], "exam": exam}]



def test_deleting_an_exam_never_touches_what_tala_central_receives(clients):
    """A hospital cannot delete data held by the TALA team: the results, without the patient, still go."""
    doctor, chef = clients
    Link.objects.create(pk=1, address="https://central.tala.cd", key="cle")
    exam = analyse(doctor, "L1#12.dcm")["exam"]
    assert chef.delete(f"/api/breast/exams/{exam}").status_code == 204
    assert [(o.kind, o.data["exam"]) for o in Outgoing.objects.all()] == [("exam", exam)]


def test_backups_of_the_hospital_server_carry_every_column_of_the_history():
    """A new column left out would be lost when a backup is restored, or make the restore fail."""
    from tala.hospital_server import backup

    assert [f.column for f in Exam._meta.fields] == list(backup.COLUMNS)
    assert set(backup.SINCE) <= set(backup.COLUMNS)

