"""Updates, from their announcement to a checked installer on this computer.

A hospital server, or a computer used alone, downloads them once an administrator allowed it. A computer connected to a
hospital server gets them from it. This only prepares files: a person starts the installer, in the app or the menu.
"""
from __future__ import annotations

import sys
from collections.abc import Callable, Iterator
from pathlib import Path

from django.conf import settings

from tala.accounts import service as accounts
from tala.accounts.models import Event
from tala.shared.background import Background
from tala.shared.config import version
from tala.updates import store
from tala.updates.manifest import SYSTEMS, File, Manifest, NotAnUpdate, numbers, read
from tala.updates.models import Update
from tala.updates.receiver import Receiver
from tala.updates.store import CannotReceive, Source

RETRY_SECONDS = 5 * 60
FindUrl = Callable[[str, str], str]  # the address of the installer of a version for a system, or CannotReceive
receiver = Receiver()
downloads = Background(RETRY_SECONDS, "Updates")


class UpdateProblem(Exception):
    """With a message in French for the user."""


def this_system() -> str:
    """"" where there is no installer."""
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "")


def known() -> tuple[Update, Manifest | None]:
    """The update to use here. A hospital server keeps the one it already runs: its computers still need it."""
    update = Update.get()
    try:
        manifest = read(update.manifest, settings.UPDATE_PUBLIC_KEY) if update.manifest else None
    except NotAnUpdate:
        return update, None
    if manifest is not None:
        ours, theirs = numbers(version()), numbers(manifest.version)
        if theirs < ours or (theirs == ours and not settings.IS_HOSPITAL_SERVER):
            manifest = None
    return update, manifest


def announce(text: str) -> Manifest:
    """From TALA Central, the hospital server or a USB stick. A newer one must be allowed again."""
    try:
        new = read(text, settings.UPDATE_PUBLIC_KEY)
    except NotAnUpdate as exc:
        raise UpdateProblem("Ce fichier n'est pas une mise à jour signée par l'équipe TALA.") from exc
    if numbers(new.version) < numbers(version()):
        raise UpdateProblem(
            f"Cette mise à jour ({new.version}) est plus ancienne que la version installée ({version()}).")
    update, current = known()
    if current is None or numbers(new.version) > numbers(current.version):
        update.manifest, update.approved_by = text.strip(), ""
        update.save()
        store.keep_only(new)
        receiver.forget_problems()
    return new


def approve(by: str, computer: str = "") -> None:
    update, manifest = known()
    if manifest is None:
        raise UpdateProblem("Il n'y a pas de mise à jour à autoriser.")
    if not update.approved_by:
        update.approved_by = by
        update.save()
        accounts.record(Event.Action.UPDATE_ALLOWED, by, f"Version {manifest.version}", computer)
    downloads.soon()


def accept_approval() -> None:
    """On a connected computer: an administrator allowed it on the hospital server, whose log says who."""
    update, manifest = known()
    if manifest is not None and not update.approved_by:
        update.approved_by = accounts.SERVER
        update.save()


def file_for(system: str) -> tuple[Manifest, File]:
    """Only once allowed."""
    update, manifest = known()
    if manifest is None or system not in manifest.files:
        raise UpdateProblem("Il n'y a pas de mise à jour pour cet ordinateur.")
    if not update.approved_by:
        raise UpdateProblem("Un administrateur doit d'abord autoriser cette mise à jour.")
    return manifest, manifest.files[system]


def need(system: str) -> None:
    """Someone in this hospital uses this system: its installer is worth downloading."""
    update, manifest = known()
    if manifest is not None and system in SYSTEMS and system not in update.systems:
        update.systems = [*update.systems, system]
        update.save()
        downloads.soon()


def state(system: str) -> dict:
    update, manifest = known()
    file = manifest.files.get(system) if manifest else None
    if file is None:
        return {"version": version(), "available": None}
    complete = store.is_complete(manifest, file)
    return {
        "version": version(),
        "available": {"version": manifest.version, "notes": manifest.notes},
        "approved": bool(update.approved_by),
        "ready": complete,
        "progress": 1 if complete else min(store.received(manifest, file) / file.size, 0.99),
        "problem": "" if complete else receiver.problem(system),
        "manifest": update.manifest,
    }


def receive(system: str, source: Source) -> None:
    receiver.fetch(system, *file_for(system), source)


def download(system: str, find_url: FindUrl) -> None:
    """From the internet."""
    manifest, file = file_for(system)

    def read(start: int) -> Iterator[bytes]:
        # The address is asked for each time: it only works for a while.
        yield from store.from_url(file.url or find_url(manifest.version, system))(start)

    receiver.fetch(system, manifest, file, read)


def installer(system: str) -> Path:
    """Ready to be started: its fingerprint is checked again, as it may have waited here for days."""
    manifest, file = file_for(system)
    if not store.is_complete(manifest, file):
        raise UpdateProblem("La mise à jour n'est pas encore complète.")
    target = store.path(manifest, file)
    if not store.is_genuine(target, file):
        target.unlink()
        raise UpdateProblem("Le fichier de la mise à jour a été modifié : il a été supprimé. Réessayez.")
    return target


def import_from(folder: Path) -> tuple[Manifest, list[str]]:
    """From a USB stick: the signed file, and the installers next to it. Returns what was copied."""
    texts = [f.read_text(encoding="utf-8", errors="replace") for f in sorted(folder.glob("*.talaupdate"))
             if f.stat().st_size < 100_000] if folder.is_dir() else []
    if not texts:
        raise UpdateProblem("Aucune mise à jour TALA dans ce dossier : il doit contenir un fichier .talaupdate.")
    manifest = max((announce(text) for text in texts), key=lambda m: numbers(m.version))
    copied = []
    for system, file in manifest.files.items():
        if (folder / file.name).is_file():
            try:
                store.receive(manifest, file, store.from_path(folder / file.name))
            except (CannotReceive, OSError) as exc:
                raise UpdateProblem(str(exc) if isinstance(exc, CannotReceive) else "La clé USB n'a pas pu être lue.") \
                    from exc
            copied.append(system)
    return manifest, copied


def start(find_url: FindUrl) -> None:
    """In the background, where updates come from the internet."""
    downloads.start(lambda: _download_what_is_missing(find_url))


def _download_what_is_missing(find_url: FindUrl) -> None:
    update, manifest = known()
    store.keep_only(manifest)
    if manifest is None or not update.approved_by:
        return
    for system in update.systems:
        if system in manifest.files and not store.is_complete(manifest, manifest.files[system]):
            download(system, find_url)
