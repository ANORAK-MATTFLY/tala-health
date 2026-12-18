"""The history of exams on this computer: kept, found, opened, and deleted by an administrator.

Each of these is in the access log, with the exam's reference and never the patient. A result never changes: a new
analysis makes a new exam. Only the patient's details may be completed or corrected.
"""
from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from tala.accounts import service as accounts
from tala.accounts.models import Event
from tala.exams import protection
from tala.exams.models import Exam
from tala.exams.protection import Box
from tala.shared.config import version

PAGE = 50
PATIENT_FIELDS = ("name", "number", "birth_date", "study_date", "accession_number", "study_uid")
log = logging.getLogger("tala")


class UnknownExam(Exception):
    """With a message in French."""


@dataclass(frozen=True)
class Found:
    exams: list[dict]
    next: int | None  # where the next page starts; None at the end


def reference(exam_id: str) -> str:
    """As shown to people, and in the log."""
    return exam_id[:8].upper()


def _box() -> Box:
    return protection.box(Path(settings.EXAMS_KEY), may_create=not Exam.objects.exists())


def _patient(given: dict | None) -> dict:
    given = given or {}
    return {field: str(given.get(field) or "").strip()[:200] for field in PATIENT_FIELDS}


def save(exam_id: str, analysis: dict, by: str, computer: str = "") -> None:
    """An analysis as answered to the app, without its images."""
    box = _box()
    result = {
        "breasts": analysis["breasts"],
        "views": [{key: value for key, value in view.items() if key not in ("image", "overlay")}
                  for view in analysis["results"]],
        "problems": analysis["problems"],
        "evaluation": analysis["evaluation"],
    }
    Exam.objects.create(
        id=exam_id, analysed_by=by[:200], computer=_computer(computer), model=analysis["model"][:200],
        model_version=settings.MODEL_VERSION, threshold=analysis["evaluation"]["threshold"], app_version=version(),
        summary=[{"side": b["side"], "outcome": b["outcome"]} for b in analysis["breasts"]],
        sealed_result=box.seal(result), sealed_patient=box.seal(_patient(analysis.get("patient"))),
    )


def _computer(address: str) -> str:
    return "" if address in ("127.0.0.1", "::1") else address[:45]


def _listed(exam: Exam, patient: dict) -> dict:
    return {"id": exam.id, "reference": reference(exam.id), "at": exam.at.isoformat(), "analysed_by": exam.analysed_by,
            "patient": patient, "breasts": exam.summary}


def _plain(text: str) -> str:
    """Without capitals or accents: "Espérance" is found with "esperance"."""
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def search(text: str = "", start: int = 0) -> Found:
    """Newest first. Every patient is decrypted to compare: nothing about her is kept in clear for an index."""
    box, words = _box(), _plain(text).split()
    found, position = [], start
    exams = list(Exam.objects.only("id", "at", "analysed_by", "summary", "sealed_patient")[start:])
    for position, exam in enumerate(exams, start):
        patient = box.open(exam.sealed_patient)
        if all(word in _plain(f"{patient['name']} {patient['number']}") for word in words):
            found.append(_listed(exam, patient))
            if len(found) > PAGE:
                return Found(found[:PAGE], position)
    return Found(found, None)


def _get(exam_id: str) -> Exam:
    exam = Exam.objects.filter(pk=exam_id).first()
    if exam is None:
        raise UnknownExam("Cet examen n'est pas, ou plus, dans l'historique.")
    return exam


def open_exam(exam_id: str, by: str, computer: str = "") -> dict:
    exam, box = _get(exam_id), _box()
    opened = {**_listed(exam, box.open(exam.sealed_patient)), **box.open(exam.sealed_result), "model": exam.model,
              "model_version": exam.model_version, "computer": exam.computer}
    accounts.record(Event.Action.EXAM_OPENED, by, f"Examen {reference(exam_id)}", computer)
    return opened


def set_patient(exam_id: str, patient: dict, by: str, computer: str = "") -> dict:
    """The result itself never changes."""
    _get(exam_id)
    details = _patient(patient)
    Exam.objects.filter(pk=exam_id).update(sealed_patient=_box().seal(details))
    accounts.record(Event.Action.PATIENT_CHANGED, by, f"Examen {reference(exam_id)}", computer)
    return details


def delete(exam_id: str, by: str, computer: str = "") -> None:
    _get(exam_id)
    _delete([exam_id])
    accounts.record(Event.Action.EXAM_DELETED, by, f"Examen {reference(exam_id)}", computer)


def delete_before(day: date, by: str, computer: str = "") -> int:
    """Those analysed before that day."""
    start = timezone.make_aware(datetime.combine(day, datetime.min.time()))
    ids = list(Exam.objects.filter(at__lt=start).values_list("id", flat=True))
    _delete(ids)
    accounts.record(Event.Action.EXAMS_DELETED, by, f"{len(ids)} examens avant le {day:%d/%m/%Y}", computer)
    return len(ids)


def _delete(ids: list[str]) -> None:
    """Here, and in the copies made before updates: everywhere this computer kept them."""
    if not ids:
        return
    with transaction.atomic():
        Exam.objects.filter(pk__in=ids).delete()
    from tala.updates import before_update

    database = settings.DATABASES["default"]
    if database["ENGINE"].endswith("sqlite3"):
        before_update.forget(Path(database["NAME"]), Exam._meta.db_table, ids)
