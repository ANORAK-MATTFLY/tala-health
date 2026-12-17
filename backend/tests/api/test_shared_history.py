"""The history of exams shared through a real hospital server, with its PostgreSQL and its backups."""
import io
import json
import re
import time
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from tala.api import container
from tala.api.container import UseCases
from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase
from tala.exams.models import Exam
from tala.hospital_link import connection
from tala.hospital_link import exams as shared
from tala.hospital_link import service as hospital_link
from tala.hospital_server import backup
from tests.api.test_hospital_server import computer, cut_off, server, signed_in  # noqa: F401  (fixtures)
from tests.fakes import FakeCatalog, FakeDecoder, FakeDetector, policy


@pytest.fixture(autouse=True)
def model(monkeypatch):
    analyze = AnalyzeMammograms(FakeDecoder(), FakeDetector(), policy(0.5))
    use_cases = UseCases(analyze, RunDemoCase(FakeCatalog(), analyze))
    monkeypatch.setattr(container, "use_cases", lambda: use_cases)


def analyse(client, headers, name):
    answer = client.post("/api/breast/analyses", {"files": [SimpleUploadedFile(name, b"x")]}, headers=headers)
    return answer.json()["exam"]


def listed(client, headers, words=""):
    return client.get("/api/breast/exams", {"q": words}, headers=headers).json()


def another_computer():
    """Its own history is empty: what it shows comes from the server."""
    Exam.objects.all().delete()


def in_backups(folder, exam):
    cipher, found = backup._cipher(backup.code(folder)), []
    for file in backup.existing(folder):
        with zipfile.ZipFile(io.BytesIO(cipher.decrypt(file.read_bytes()))) as archive:
            found.append(exam in archive.read(backup.EXAMS).decode())
    return found


def test_every_computer_sees_the_exams_of_the_hospital_and_the_server_logs_them(server, computer):
    doctor = signed_in(computer)
    exam = analyse(computer, doctor, "L1#12.dcm")
    assert listed(computer, doctor)["exams"][0]["id"] == exam  # before the server has it
    shared.share()
    assert Exam.objects.get().on_server
    another_computer()
    found = listed(computer, doctor, "mbuyi 12")
    assert [e["id"] for e in found["exams"]] == [exam] and "only_here" not in found
    opened = computer.get(f"/api/breast/exams/{exam}", headers=doctor).json()
    assert opened["patient"]["number"] == "12" and opened["analysed_by"] == "Dr Espérance Mbuyi"
    log = server.menu("6")
    assert f"Dr Espérance Mbuyi : Analyse (Examen {exam[:8].upper()}" in log  # #25
    assert f"Examen ouvert (Examen {exam[:8].upper()}" in log
    assert "Mbuyi 12" not in log.replace("Dr Espérance Mbuyi", "")


def test_an_exam_made_while_the_server_is_down_arrives_later(server, computer, cut_off, settings_override):
    doctor = signed_in(computer)
    cut_off()
    exam = analyse(computer, doctor, "L1#13.dcm")
    found = listed(computer, doctor)
    assert "seuls les examens faits sur cet ordinateur" in found["only_here"]
    assert [e["id"] for e in found["exams"]] == [exam]
    # Named while the server does not answer: it goes with the exam.
    assert computer.patch(f"/api/breast/exams/{exam}", {"patient": {"birth_date": "1980-01-02"}}, "application/json",
                          headers=doctor).status_code == 200
    shared.share()  # nothing to do yet
    settings_override(HOSPITAL_SERVER=server.address)
    shared.share()
    another_computer()
    assert listed(computer, doctor, "13")["exams"][0]["patient"]["birth_date"] == "1980-01-02"


def test_a_deletion_reaches_every_computer_and_every_backup_and_survives_a_restore(server, computer):
    doctor = signed_in(computer)
    signed_in(computer, "Chef")
    kept, deleted = analyse(computer, doctor, "L1#14.dcm"), analyse(computer, doctor, "L1#15.dcm")
    shared.share()
    shown = server.menu("7", "")
    backup_code = re.search(r"Code de sauvegarde : (\S{29})", shown)[1]
    made = re.search(r"Sauvegarde faite : (.+)", shown)[1].strip()
    assert in_backups(server.folder, deleted)[0]

    assert computer.delete(f"/api/breast/exams/{deleted}", headers=doctor).status_code == 403
    # Deleted on the server by an administrator, from another computer: this one follows.
    chefs_login = hospital_link.logins.all()[-1][1]  # signed in last
    status, _ = connection.ask("DELETE", f"/api/breast/exams/{deleted}", token=chefs_login)
    assert status == 204
    assert Exam.objects.filter(pk=deleted).exists()
    shared.share()
    assert not Exam.objects.filter(pk=deleted).exists() and Exam.objects.filter(pk=kept).exists()
    deadline = time.time() + 30
    while any(in_backups(server.folder, deleted)):
        assert time.time() < deadline, "still in a backup"
        time.sleep(0.5)
    assert any(in_backups(server.folder, kept))

    # A backup restored on the same server: the deleted exam stays deleted.
    assert "Sauvegarde restaurée" in server.menu("8", made, backup_code, "OUI")
    assert server.process.wait(timeout=60) == 1
    server.start()
    another_computer()
    ids = [e["id"] for e in listed(computer, signed_in(computer))["exams"]]
    assert kept in ids and deleted not in ids


def test_an_administrator_deletes_through_any_computer(server, computer):
    doctor, chef = signed_in(computer), signed_in(computer, "Chef")
    exam = analyse(computer, doctor, "L1#16.dcm")
    shared.share()
    assert computer.delete(f"/api/breast/exams/{exam}", headers=chef).status_code == 204
    assert not Exam.objects.filter(pk=exam).exists()
    another_computer()
    assert exam not in [e["id"] for e in listed(computer, chef)["exams"]]
    assert "Examen supprimé" in server.menu("6")
    assert json.dumps(listed(computer, chef))  # still answers
