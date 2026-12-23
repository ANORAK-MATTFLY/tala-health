"""What TALA Central is told, and when. Everything waits in the database until there is a connection.

A computer used alone, or a hospital server, talks to TALA Central. A computer connected to a hospital server gives what
it has to that server instead (`relay`), which passes it on: only one computer of the hospital needs the internet.
"""
from __future__ import annotations

import base64
import logging
import platform
import uuid
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from tala.central import client, computer, licence
from tala.central.models import HelpRequest, Link, Outgoing
from tala.shared.background import Background
from tala.shared.config import version
from tala.updates import service as updates
from tala.updates.store import CannotReceive

EVERY_SECONDS = 15 * 60
BATCH = 100
RECENT = 20  # analyses, for the usual time of this computer
MAX_WAITING_IMAGES = 200  # a hospital without internet for long must not fill its disk
log = logging.getLogger("tala")
sending = Background(EVERY_SECONDS, "Nothing could be sent")

Relay = Callable[[list[dict]], bool]


class CentralProblem(Exception):
    """With a message in French for the user."""


# --- The connection, for the administrator

def connect(address: str, code: str) -> None:
    try:
        address = client.normalise(address)
    except ValueError as exc:
        raise CentralProblem("Cette adresse n'est pas valide. Elle commence par https://.") from exc
    try:
        status, body = client.call(address, "POST", "/api/v1/enroll", data={
            "code": code[:100], "kind": _kind(), "version": version()})
    except client.UNREACHABLE as exc:
        log.warning("TALA Central does not answer: %r", exc)
        raise CentralProblem("TALA Central ne répond pas à cette adresse. Vérifiez-la, et la connexion à internet.") \
            from exc
    if status != 200:
        raise CentralProblem(body["message"] if status == 403 else "TALA Central a refusé la connexion. Réessayez.")
    link = Link.get()
    link.address, link.key, link.licence_public_key = address, body["key"], body["licence_public_key"]
    link.images_accepted, link.problem, link.last_sync = False, "", timezone.now()
    take_answer(link, body)
    send_soon()


def disconnect() -> None:
    """TALA Central keeps what it received. What was waiting is deleted here."""
    Link.objects.all().delete()
    Outgoing.objects.all().delete()


def accept_images(accepted: bool) -> None:
    link = Link.get()
    if accepted and not (link.connected and link.images_allowed):
        raise CentralProblem("L'envoi d'images n'est pas prévu pour votre hôpital. Contactez l'équipe TALA.")
    link.images_accepted = accepted
    link.save()
    if not accepted:
        Outgoing.objects.filter(kind=Outgoing.Kind.IMAGE).delete()


def load_licence(text: str) -> None:
    """From a file, for a hospital without internet."""
    link = Link.get()
    public_key = link.licence_public_key or settings.LICENCE_PUBLIC_KEY
    if not public_key:
        raise CentralProblem("Connectez d'abord TALA Health à TALA Central une première fois.")
    try:
        read = licence.read(text, public_key)
    except licence.NotALicence as exc:
        raise CentralProblem("Ce fichier n'est pas une licence TALA Health valable.") from exc
    link.licence, link.licence_public_key = text.strip(), public_key
    link.hospital = link.hospital or read.hospital
    link.save()


def licensed() -> bool:
    """A licence that has not expired: without one, nobody may create their own account."""
    link = Link.get()
    try:
        return bool(link.licence) and licence.read(link.licence, link.licence_public_key).state(
            timezone.localdate()) != "expired"
    except licence.NotALicence:
        return False


def state() -> dict:
    link = Link.get()
    shown = None
    if link.licence:
        try:
            read = licence.read(link.licence, link.licence_public_key)
            shown = {"plan": read.plan, "expires": read.expires.isoformat(), "state": read.state(timezone.localdate())}
        except licence.NotALicence:
            log.error("The licence cannot be read")
    newer = link.release_version and _numbers(link.release_version) > _numbers(version())
    return {
        "connected": link.connected, "address": link.address, "hospital": link.hospital, "licence": shown,
        "images_allowed": link.images_allowed, "images_accepted": link.images_accepted,
        "release": {"version": link.release_version, "notes": link.release_notes} if newer else None,
        "last_sync": link.last_sync.isoformat() if link.last_sync else None, "problem": link.problem,
        "waiting": Outgoing.objects.count(), "version": version(),
    }


def update_url(version: str, system: str) -> str:
    """A private link to the installer, which stops working within the hour."""
    link = Link.get()
    if not link.connected:
        raise CannotReceive("Cet hôpital n'est pas connecté à TALA Central : il faut la clé USB de l'équipe TALA.")
    code, body = client.call(link.address, "GET", "/api/v1/updates", key=link.key,
                             query={"version": version, "system": system})
    if code == 404:
        raise CannotReceive((body or {}).get("message") or "TALA Central ne propose pas cette version.")
    if code != 200:
        raise ConnectionError(f"TALA Central answered {code}")
    return body["url"]


# --- What is sent

def _connected_somewhere() -> bool:
    """A computer does not know whether its hospital server is connected: the server decides."""
    return bool(settings.HOSPITAL_SERVER) or Link.get().connected


def new_exam() -> str:
    """The identifier of an exam: the same in the history, at TALA Central and in the doctor's opinion."""
    return uuid.uuid4().hex


def add_exam(analysis: dict, images: int, seconds: float, exam: str | None = None) -> str:
    """The figures of an analysis, as answered to the app; its identifier, also when nothing will be sent. Never the
    patient: only the fields named here go."""
    exam = exam or new_exam()
    link = Link.get()
    link.recent_seconds = [*link.recent_seconds, round(seconds, 1)][-RECENT:]
    link.save()
    if _connected_somewhere():
        Outgoing.put(f"exam:{exam}", Outgoing.Kind.EXAM, {
            "exam": exam, "day": date.today().isoformat(), "model": analysis["model"],
            "threshold": analysis["evaluation"]["threshold"], "version": version(), "seconds": round(seconds, 1),
            "images": images,
            # Field by field: an addition to the app's answer must not be sent by accident.
            "breasts": [{"side": b["side"], "views": b["views"], "score": b["score"], "flagged": b["flagged"],
                         "outcome": b["outcome"]} for b in analysis["breasts"]],
        })
        send_soon()
    return exam


def add_feedback(exam: str, side: str, agrees: bool, conclusion: str, basis: str) -> None:
    if not _connected_somewhere():
        raise CentralProblem("Votre avis ne peut pas être envoyé : cet hôpital n'est pas connecté à TALA Central.")
    Outgoing.put(f"feedback:{exam}:{side}", Outgoing.Kind.FEEDBACK,
                 {"exam": exam, "side": side, "agrees": agrees, "conclusion": conclusion, "basis": basis})
    send_soon()


def add_images(exam: str, images: list[dict]) -> None:
    """`images`: side, view and png (base64), already anonymised."""
    if Outgoing.objects.filter(kind=Outgoing.Kind.IMAGE).count() >= MAX_WAITING_IMAGES:
        raise CentralProblem("Trop d'images attendent déjà d'être envoyées. Réessayez quand internet sera revenu.")
    for image in images:
        uid = f"image:{exam}:{image['side']}:{image['view']}"
        Outgoing.put(uid, Outgoing.Kind.IMAGE, {
            # Always the same: sent twice, TALA Central keeps one.
            "image": uuid.uuid5(uuid.NAMESPACE_URL, uid).hex, "exam": exam, "side": image["side"],
            "view": image["view"],
        }, base64.b64decode(image["png"]))
    send_soon()


# --- Requests for help (#39)

MAX_MESSAGE = 4000
MAX_LOGS = 60_000  # characters: TALA Central takes at most 1 MB a sync
MAX_WAITING_HELP = 5


def ask_for_help(author: str, message: str, logs: str = "") -> HelpRequest:
    """On a computer used alone or the hospital server: kept here, and sent as soon as there is internet."""
    if not Link.get().connected:
        raise CentralProblem("Votre demande ne peut pas partir : cet hôpital n'est pas connecté à TALA Central. Un "
                             "administrateur peut l'y connecter (son nom > TALA Central), avec le code donné par "
                             "l'équipe TALA.")
    message = message.strip()
    if not message:
        raise CentralProblem("Écrivez votre message.")
    if len(message) > MAX_MESSAGE:
        raise CentralProblem(f"Votre message dépasse {MAX_MESSAGE} caractères.")
    if Outgoing.objects.filter(kind=Outgoing.Kind.HELP).count() >= MAX_WAITING_HELP:
        raise CentralProblem("Plusieurs demandes attendent déjà d'être envoyées. Elles partiront quand internet sera "
                             "revenu.")
    logs = logs[-MAX_LOGS:]
    with transaction.atomic():
        request = HelpRequest.objects.create(uid=uuid.uuid4().hex, author=author[:200], message=message,
                                             logs=bool(logs))
        Outgoing.put(f"help:{request.uid}", Outgoing.Kind.HELP,
                     {"request": request.uid, "author": request.author, "message": message, "logs": logs})
    send_soon()
    return request


def help_requests() -> list[HelpRequest]:
    """The latest first; whether each has left: it waits as long as it is in Outgoing."""
    waiting = {o.data["request"] for o in Outgoing.objects.filter(kind=Outgoing.Kind.HELP)}
    requests = list(HelpRequest.objects.order_by("-at", "-pk")[:50])
    for r in requests:
        r.sent = r.uid not in waiting
    return requests


def _take_answers(answers: list) -> None:
    """The team's answers, given again at each sync for a while: the same one changes nothing."""
    for given in answers[:200]:
        try:
            uid, text, at = str(given["request"]), str(given["text"]), datetime.fromisoformat(given["at"])
        except (KeyError, TypeError, ValueError):
            log.error("An answer of TALA Central cannot be read")
            continue
        HelpRequest.objects.filter(uid=uid).exclude(answer=text[:MAX_MESSAGE], answered_at=at).update(
            answer=text[:MAX_MESSAGE], answered_at=at)


def receive(items: list[dict]) -> None:
    """On the hospital server: from a computer. TALA Central checks every field."""
    link = Link.get()
    if not link.connected:
        return
    for item in items:
        content = item.get("content")
        if item["kind"] == Outgoing.Kind.IMAGE and not (link.images_allowed and link.images_accepted):
            continue
        Outgoing.put(item["uid"][:100], item["kind"], item["data"], base64.b64decode(content) if content else None)
    send_soon()


# --- Sending

def send_soon() -> None:
    sending.soon()


def start(status: Callable[[], dict] = dict, relay: Relay | None = None) -> None:
    """In the background, for as long as the server runs. `status`: more about this installation for TALA Central."""
    def work() -> None:
        if relay:
            describe_this_computer()
            relay_all(relay)
        else:
            send_all(status())

    sending.start(work)


def this_computer() -> dict:
    """For TALA Central: this computer, without the name of anyone."""
    return computer.facts(Path(settings.DATA_DIR), Link.get().recent_seconds)


def describe_this_computer() -> None:
    """On a computer connected to a hospital server: waits, like the rest, to be given to it. Replaced each time."""
    facts = this_computer()
    Outgoing.put(f"computer:{facts['computer']}", Outgoing.Kind.COMPUTER, facts)


def relay_all(relay: Relay) -> None:
    while batch := _next_to_relay():
        items = [{"uid": o.uid, "kind": o.kind, "data": o.data,
                  "content": base64.b64encode(o.content).decode() if o.content is not None else None} for o in batch]
        if not relay(items):
            return
        Outgoing.objects.filter(pk__in=[o.pk for o in batch]).delete()


def _next_to_relay() -> list[Outgoing]:
    """Images one by one: the hospital server refuses a request above 2.5 MB, and an image can take 1.9 MB."""
    figures = list(Outgoing.objects.exclude(kind=Outgoing.Kind.IMAGE).order_by("pk")[:BATCH])
    return figures or list(Outgoing.objects.order_by("pk")[:1])


def send_all(status: dict) -> None:
    link = Link.get()
    if not link.connected:
        return
    try:
        problem = _send_figures(link, status) or _send_images(link)
    except client.UNREACHABLE as exc:
        log.warning("TALA Central does not answer: %r", exc)
        problem = "TALA Central ne répond pas. Les données seront envoyées plus tard."
    Link.objects.filter(pk=link.pk).update(problem=problem)


def _send_figures(link: Link, status: dict) -> str:
    """At least one call, even with nothing to send: it says that this installation works, and brings the licence."""
    while True:
        waiting = Outgoing.objects.exclude(kind=Outgoing.Kind.IMAGE).order_by("pk")
        batch = list(waiting[:BATCH])
        code, body = client.call(link.address, "POST", "/api/v1/sync", key=link.key, data={
            "version": version(), "kind": _kind(),
            "status": {"system": platform.platform()[:100], "pending": Outgoing.objects.count(), **status},
            "items": [{"kind": o.kind, **o.data} for o in batch],
        })
        if code != 200:
            log.error("TALA Central answered %s: %s", code, body)
            return body["message"] if code == 401 else "TALA Central a rencontré une erreur. Nouvel essai plus tard."
        if body["refused"]:
            log.error("TALA Central refused %s items", body["refused"])
        Outgoing.objects.filter(pk__in=[o.pk for o in batch]).delete()
        link = Link.get()
        if not link.connected:  # disconnected meanwhile
            return ""
        link.last_sync = timezone.now()
        take_answer(link, body)
        if len(batch) < BATCH:
            return ""


def _send_images(link: Link) -> str:
    while True:
        link = Link.get()
        images = Outgoing.objects.filter(kind=Outgoing.Kind.IMAGE).order_by("pk")
        if not (link.connected and link.images_allowed and link.images_accepted):
            images.delete()
            return ""
        image = images.first()
        if image is None:
            return ""
        query = {name: image.data[name] for name in ("exam", "side", "view")}
        code, body = client.call(link.address, "PUT", f"/api/v1/images/{image.data['image']}", key=link.key,
                                 query=query, content=bytes(image.content))
        if code == 401 or code >= 500:
            return "TALA Central n'a pas pu recevoir les images. Nouvel essai plus tard."
        if code != 200:
            log.error("TALA Central refused an image: %s %s", code, body)
        image.delete()  # received, or never acceptable


def take_answer(link: Link, body: dict) -> None:
    """What TALA Central says about this hospital: its licence, what it may send, and the latest version."""
    link.hospital = body["hospital"][:200]
    link.licence = body["licence"] or link.licence
    link.images_allowed = body["images_allowed"]
    release = body["release"] or {"version": "", "notes": ""}
    link.release_version, link.release_notes = release["version"][:40], release["notes"]
    link.study = _study(body.get("study"))  # none from an older TALA Central
    link.save()
    _take_answers(body.get("answers") or [])  # none from an older TALA Central
    for announced in (release, body.get("model") or {}):  # no `model`: an older TALA Central
        if announced.get("manifest"):
            try:
                updates.announce(announced["manifest"])
            except updates.UpdateProblem as exc:
                log.error("The update announced by TALA Central is refused: %s", exc)


def _study(given: object) -> dict:
    try:
        study = {"id": str(given["id"])[:40], "name": str(given["name"])[:200],  # type: ignore[index]
                 "start": date.fromisoformat(given["start"]).isoformat(),  # type: ignore[index]
                 "end": date.fromisoformat(given["end"]).isoformat(),  # type: ignore[index]
                 "follow_up_months": int(given["follow_up_months"])}  # type: ignore[index]
    except (TypeError, KeyError, ValueError):
        return {}
    return study if study["id"] else {}


# --- A study (#36): every exam of a period, with its confirmed outcome

def current_study() -> dict | None:
    """Open at TALA Central: exams of its dates enter it, and outcomes can be given until the team closes it."""
    return Link.get().study or None


def study_of(day: date) -> str:
    """The study an exam of that day is part of; "" for none."""
    study = current_study()
    return study["id"] if study and study["start"] <= day.isoformat() <= study["end"] else ""


def add_outcome(exam: str, study: str, outcome: dict) -> None:
    """Never the patient: the outcome of each breast, or why the exam was left out."""
    if Link.get().connected:
        Outgoing.put(f"outcome:{exam}", Outgoing.Kind.OUTCOME, {"exam": exam, "study": study, **outcome})
        send_soon()


def _kind() -> str:
    return "server" if settings.IS_HOSPITAL_SERVER else "computer"


def _numbers(text: str) -> list[int]:
    return [int(part) if part.isdigit() else 0 for part in text.split(".")]
