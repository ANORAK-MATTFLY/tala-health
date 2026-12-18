"""The history of exams on this computer: kept, found, opened, and deleted by an administrator.

Each of these is in the access log, with the exam's reference and never the patient. A result never changes: a new
analysis makes a new exam. Only the patient's details may be completed or corrected.
"""
from __future__ import annotations

import logging
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from tala.accounts import service as accounts
from tala.accounts.models import Event
from tala.central import service as central
from tala.exams import protection
from tala.exams.models import Exam, Forgotten
from tala.exams.protection import Box
from tala.shared.config import version

PAGE = 50
# What a breast turned out to be, as the protocol of the study defines it.
OUTCOMES = {"cancer": "Cancer, confirmé par biopsie", "benign": "Pas de cancer, confirmé par biopsie",
            "no_cancer_followup": "Pas de cancer au suivi"}
SENT_AT_ONCE = 20
# Called with the references of the exams deleted, once they are: the hospital server also rewrites its backups.
after_deletion: list[Callable[[list[str]], None]] = []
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
    return protection.box(Path(settings.EXAMS_KEY), may_create=not Exam.objects.exists(),
                          machine=settings.IS_HOSPITAL_SERVER)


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
        id=exam_id, study=central.study_of(timezone.localdate()),
        analysed_by=by[:200], computer=_computer(computer), model=analysis["model"][:200],
        model_version=settings.MODEL_VERSION, threshold=analysis["evaluation"]["threshold"], app_version=version(),
        summary=[{"side": b["side"], "outcome": b["outcome"]} for b in analysis["breasts"]],
        sealed_result=box.seal(result), sealed_patient=box.seal(_patient(analysis.get("patient"))),
    )


def _computer(address: str) -> str:
    return "" if address in ("127.0.0.1", "::1") else address[:45]


def _listed(exam: Exam, patient: dict) -> dict:
    return {"id": exam.id, "reference": reference(exam.id), "at": exam.at.isoformat(), "analysed_by": exam.analysed_by,
            "patient": patient, "breasts": exam.summary, "study": exam.study, "outcome": exam.outcome}


def _plain(text: str) -> str:
    """Without capitals or accents: "Espérance" is found with "esperance"."""
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def search(text: str = "", start: int = 0, waiting_only: bool = False, outcome_missing: bool = False) -> Found:
    """Newest first. Every patient is decrypted to compare: nothing about her is kept in clear for an index.
    `waiting_only`: those that the hospital server does not have yet. `outcome_missing`: those of the current study."""
    box, words = _box(), _plain(text).split()
    found, position = [], start
    chosen = Exam.objects.filter(on_server=False) if waiting_only else Exam.objects.all()
    if outcome_missing:
        study = central.current_study()
        chosen = chosen.filter(study=study["id"] if study else "-", outcome={})
    exams = list(chosen.only("id", "at", "analysed_by", "summary", "sealed_patient")[start:])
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
    ids = before(day)
    _delete(ids)
    accounts.record(Event.Action.EXAMS_DELETED, by, f"{len(ids)} examens avant le {day:%d/%m/%Y}", computer)
    return len(ids)


def _delete(ids: list[str]) -> None:
    """Here, and in the copies made before updates: everywhere this computer kept them."""
    if not ids:
        return
    with transaction.atomic():
        Exam.objects.filter(pk__in=ids).delete()
        known = set(Forgotten.objects.filter(exam__in=ids).values_list("exam", flat=True))
        Forgotten.objects.bulk_create([Forgotten(exam=i) for i in ids if i not in known])
    for then in after_deletion:
        then(ids)
    from tala.updates import before_update

    database = settings.DATABASES["default"]
    if database["ENGINE"].endswith("sqlite3"):
        before_update.forget(Path(database["NAME"]), Exam._meta.db_table, ids)


def has(exam_id: str) -> bool:
    return Exam.objects.filter(pk=exam_id).exists()


def has_waiting(exam_id: str) -> bool:
    return Exam.objects.filter(pk=exam_id, on_server=False).exists()


def before(day: date) -> list[str]:
    start = timezone.make_aware(datetime.combine(day, datetime.min.time()))
    return list(Exam.objects.filter(at__lt=start).values_list("id", flat=True))


def delete_here(ids: list[str]) -> None:
    """On a computer: what its hospital server has deleted, or what an administrator deleted there through this one."""
    _delete([i for i in ids if Exam.objects.filter(pk=i).exists()])


# --- Between a computer and its hospital server

def as_sent(exam: Exam, box: Box) -> dict:
    """In clear: they travel inside the connection to the hospital server, which is encrypted and checked by its
    code."""
    return {"id": exam.id, "at": exam.at.isoformat(), "analysed_by": exam.analysed_by, "model": exam.model,
            "model_version": exam.model_version, "threshold": exam.threshold, "app_version": exam.app_version,
            "summary": exam.summary, "result": box.open(exam.sealed_result), "patient": box.open(exam.sealed_patient)}


def waiting() -> list[dict]:
    """On a computer: what its hospital server does not have yet, oldest first."""
    box = _box()
    return [as_sent(e, box) for e in Exam.objects.filter(on_server=False).order_by("at")[:SENT_AT_ONCE]]


def mark_sent(sent: list[dict]) -> None:
    """Only if they did not change meanwhile: a patient named during the sending goes again."""
    box = _box()
    for item in sent:
        exam = Exam.objects.filter(pk=item["id"], on_server=False).first()
        if exam is not None and box.open(exam.sealed_patient) == item["patient"]:
            Exam.objects.filter(pk=exam.pk).update(on_server=True)


def set_patient_here(exam_id: str, patient: dict, by: str) -> None:
    """On a computer, when its hospital server does not answer: sent again later."""
    set_patient(exam_id, patient, by)
    Exam.objects.filter(pk=exam_id).update(on_server=False)


def received(items: list[dict], computer: str) -> None:
    """On the hospital server: the exams of a computer, new or with their patient changed. Each new one is in its log
    (#25). One deleted for good is not taken back."""
    box = _box()
    forgotten = set(Forgotten.objects.filter(exam__in=[i["id"] for i in items]).values_list("exam", flat=True))
    for item in items:
        if item["id"] in forgotten:
            continue
        patient = _patient(item["patient"])
        exam = Exam.objects.filter(pk=item["id"]).first()
        if exam is None:
            day = datetime.fromisoformat(item["at"]).astimezone(timezone.get_current_timezone()).date()
            Exam.objects.create(
                id=item["id"], at=item["at"], study=central.study_of(day), analysed_by=item["analysed_by"][:200],
                computer=_computer(computer),
                model=item["model"][:200], model_version=item["model_version"][:20], threshold=item["threshold"],
                app_version=item["app_version"][:20], summary=item["summary"], sealed_result=box.seal(item["result"]),
                sealed_patient=box.seal(patient), on_server=True)
            accounts.record(Event.Action.ANALYSED, item["analysed_by"], f"Examen {reference(item['id'])}", computer)
        elif box.open(exam.sealed_patient) != patient:
            Exam.objects.filter(pk=exam.pk).update(sealed_patient=box.seal(patient))
            accounts.record(Event.Action.PATIENT_CHANGED, item["analysed_by"], f"Examen {reference(item['id'])}",
                            computer)


def forgotten_after(after: int) -> list[dict]:
    """On the hospital server: the exams deleted since, for the computers to delete their copy."""
    return [{"id": f.id, "exam": f.exam} for f in Forgotten.objects.filter(id__gt=after).order_by("id")[:500]]


def last_followed() -> int:
    """On a computer: where it is in the list of its hospital server."""
    return Forgotten.objects.filter(server_id__isnull=False).order_by("-server_id").values_list(
        "server_id", flat=True).first() or 0


def follow(deleted: list[dict]) -> None:
    """On a computer: deletes its copy of what its hospital server deleted."""
    delete_here([d["exam"] for d in deleted])
    for d in deleted:
        Forgotten.objects.update_or_create(exam=d["exam"], defaults={"server_id": d["id"]})


# --- A study of TALA Central (#36)

class OutcomeRefused(Exception):
    """With a message in French."""


def study_summary() -> dict | None:
    """The current study, and where the hospital is with it."""
    study = central.current_study()
    if study is None:
        return None
    exams = Exam.objects.filter(study=study["id"])
    return {**study, "exams": exams.count(), "missing": exams.filter(outcome={}).count(),
            "excluded": exams.filter(outcome__has_key="excluded").count()}


def set_outcome(exam_id: str, given: dict, by: str, computer: str = "") -> dict:
    """The confirmed outcome of each breast, or why the exam is left out. It may be corrected while the study is
    open."""
    exam = _get(exam_id)
    study = central.current_study()
    if not exam.study or study is None or exam.study != study["id"]:
        raise OutcomeRefused("Cet examen ne fait pas partie d'une étude en cours.")
    reason = str(given.get("excluded") or "").strip()[:300]
    if reason:
        outcome: dict = {"excluded": reason}
    else:
        breasts = {side: code for side, code in (given.get("breasts") or {}).items()}
        sides = {b["side"] for b in exam.summary if b["side"]}
        if not sides:
            raise OutcomeRefused("On ne sait pas quel sein montrent ces images : laissez cet examen hors de l'étude.")
        if set(breasts) != sides or not set(breasts.values()) <= set(OUTCOMES):
            raise OutcomeRefused("Indiquez le résultat confirmé de chaque sein analysé.")
        outcome = {"breasts": breasts}
    Exam.objects.filter(pk=exam.pk).update(outcome=outcome, outcome_by=by[:200], outcome_at=timezone.now())
    accounts.record(Event.Action.OUTCOME_RECORDED, by, f"Examen {reference(exam_id)}", computer)
    central.add_outcome(exam_id, exam.study, outcome)
    return outcome

