"""Updates of the app and of the model, from their announcement to a checked file on this computer.

A hospital server, or a computer used alone, downloads them once an administrator allowed it. A computer connected to a
hospital server gets them from it. For the app, a person then starts the installer, in the app or the menu. A model is
used from the next start of the app (installed_model.py).

The app and the model are announced and allowed separately: `kind` says which one it is about.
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
from tala.updates import installed_model, store
from tala.updates.installed_model import BadModel, Models
from tala.updates.manifest import APP, KINDS, MODEL, File, Kind, Manifest, NotAnUpdate, kind_of, numbers, read
from tala.updates.models import Update
from tala.updates.receiver import Receiver
from tala.updates.store import CannotReceive, Source

RETRY_SECONDS = 5 * 60
FindUrl = Callable[[str, str], str]  # the address of the file of a version for a system, or CannotReceive
receiver = Receiver()
downloads = Background(RETRY_SECONDS, "Updates")


class UpdateProblem(Exception):
    """With a message in French for the user."""


def this_system() -> str:
    """"" where there is no installer."""
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "")


def systems_here() -> list[str]:
    """Whose installer suits this computer, the best one first: without a model when there is already one here."""
    system = this_system()
    return [f"{system}-app", system] if system and settings.MODEL_VERSION else [system]


def installed(kind: Kind = APP) -> str:
    return version() if kind is APP else settings.MODEL_VERSION or "0.0.0"


def _models() -> Models | None:
    """None where models are not handled: on the hospital server, which only passes them on, and with `make run`."""
    return Models(Path(settings.MODELS_DIR)) if settings.MODELS_DIR else None


def known(kind: Kind = APP) -> tuple[Update, Manifest | None]:
    """The update to use here. A hospital server keeps the one it already runs: its computers still need it."""
    update = Update.get(kind)
    try:
        manifest = read(update.manifest, settings.UPDATE_PUBLIC_KEY) if update.manifest else None
    except NotAnUpdate:
        return update, None
    if manifest is None or settings.IS_HOSPITAL_SERVER and kind is MODEL:
        return update, manifest
    ours, theirs = numbers(installed(kind)), numbers(manifest.version)
    if theirs < ours or (theirs == ours and not settings.IS_HOSPITAL_SERVER) or not _usable_here(manifest):
        manifest = None
    return update, manifest


def _usable_here(manifest: Manifest) -> bool:
    if manifest.kind is APP:
        return True
    models = _models()
    # Another format needs a newer app first.
    return (models is not None and manifest.model_format == installed_model.FORMAT
            and manifest.version != models.refused)


def announce(text: str) -> Manifest:
    """From TALA Central, the hospital server or a USB stick. A newer one must be allowed again."""
    try:
        new = read(text, settings.UPDATE_PUBLIC_KEY)
    except NotAnUpdate as exc:
        raise UpdateProblem("Ce fichier n'est pas une mise à jour signée par l'équipe TALA.") from exc
    ours = installed(new.kind)
    if numbers(new.version) < numbers(ours):
        raise UpdateProblem(f"Cette mise à jour ({new.version}) est plus ancienne que la version installée ({ours}).")
    update, current = known(new.kind)
    if current is None or numbers(new.version) > numbers(current.version):
        if update.manifest == text.strip():
            return new  # known, but of no use here
        update.manifest, update.approved_by = text.strip(), ""
        update.save()
        store.keep_only(new, new.kind)
        receiver.forget_problems()
    return new


def approve(by: str, computer: str = "", kind: Kind = APP) -> None:
    update, manifest = known(kind)
    if manifest is None:
        raise UpdateProblem("Il n'y a pas de mise à jour à autoriser.")
    if not update.approved_by:
        update.approved_by = by
        update.save()
        what = "Version" if kind is APP else "Modèle"
        accounts.record(Event.Action.UPDATE_ALLOWED, by, f"{what} {manifest.version}", computer)
    downloads.soon()


def accept_approval(kind: Kind = APP) -> None:
    """On a connected computer: an administrator allowed it on the hospital server, whose log says who."""
    update, manifest = known(kind)
    if manifest is not None and not update.approved_by:
        update.approved_by = accounts.SERVER
        update.save()


def file_for(system: str) -> tuple[Manifest, File]:
    """Only once allowed."""
    update, manifest = known(kind_of(system))
    if manifest is None or system not in manifest.files:
        raise UpdateProblem("Il n'y a pas de mise à jour pour cet ordinateur.")
    if not update.approved_by:
        raise UpdateProblem("Un administrateur doit d'abord autoriser cette mise à jour.")
    return manifest, manifest.files[system]


def need(system: str) -> None:
    """Someone in this hospital uses this system: its file is worth downloading."""
    update, manifest = known(kind_of(system))
    if manifest is not None and system in manifest.files and system not in update.systems:
        update.systems = [*update.systems, system]
        update.save()
        downloads.soon()


def state(system: str) -> dict:
    kind = kind_of(system)
    update, manifest = known(kind)
    file = manifest.files.get(system) if manifest else None
    if manifest is None or file is None or not _suits(manifest, system):
        return {"version": installed(kind), "available": None}
    complete = _is_waiting(manifest) or store.is_complete(manifest, file)
    shown = {
        "version": installed(kind),
        "available": {"version": manifest.version, "notes": manifest.notes, "release_notes": manifest.release_notes},
        "approved": bool(update.approved_by),
        "ready": complete,
        "progress": 1 if complete else min(store.received(manifest, file) / file.size, 0.99),
        "problem": "" if complete else receiver.problem(system),
        "manifest": update.manifest,
    }
    if manifest.evaluation:
        shown["evaluation"] = vars(manifest.evaluation)
    return shown


def _suits(manifest: Manifest, system: str) -> bool:
    """An app without a model is only for a computer whose model it can use."""
    return (settings.IS_HOSPITAL_SERVER or not system.endswith("-app")
            or manifest.model_format == installed_model.FORMAT)


def _is_waiting(manifest: Manifest) -> bool:
    """A model that will be used from the next start on."""
    models = _models() if manifest.kind is MODEL else None
    return models is not None and models.waiting == manifest.version


def is_here(system: str) -> bool:
    """On this computer: the checked installer, or the model for the next start."""
    _, manifest = known(kind_of(system))
    if manifest is None or system not in manifest.files:
        return False
    if manifest.kind is MODEL and _models():
        return _is_waiting(manifest)
    return store.is_complete(manifest, manifest.files[system])


def model_problem() -> str:
    """In French; "" for none."""
    models = _models()
    if models is None or not models.refused:
        return ""
    return (f"Le modèle {models.refused} n'a pas pu démarrer sur cet ordinateur. Le modèle {installed(MODEL)} est "
            "toujours utilisé. Prévenez l'équipe TALA.")


def bring(system: str, manifest: Manifest, file: File, source: Source) -> None:
    """Receives a file, and prepares a model for the next start. Long, and without the database."""
    def prepare() -> None:
        models = _models() if manifest.kind is MODEL else None
        if models is None or _is_waiting(manifest):
            return
        package = store.path(manifest, file)
        try:
            if not store.is_genuine(package, file):
                raise BadModel("It was changed")
            models.install(package, manifest.version)
        except BadModel as exc:
            package.unlink()
            raise CannotReceive("Le fichier du modèle est abîmé : il a été supprimé.") from exc
        except OSError as exc:  # the file stays, for the next try
            raise CannotReceive("Le nouveau modèle n'a pas pu être enregistré : vérifiez la place sur le disque.") \
                from exc
        package.unlink()  # unpacked

    receiver.fetch(system, manifest, file, source, prepare)


def receive(system: str, source: Source) -> None:
    bring(system, *file_for(system), source)


def download(system: str, find_url: FindUrl) -> None:
    """From the internet."""
    manifest, file = file_for(system)

    def read(start: int) -> Iterator[bytes]:
        # The address is asked for each time: it only works for a while.
        yield from store.from_url(file.url or find_url(manifest.version, system))(start)

    bring(system, manifest, file, read)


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


def import_from(folder: Path) -> list[tuple[Manifest, list[str]]]:
    """From a USB stick: the signed files, and what they announce next to them. Returns what was copied, for the newest
    version of the app and of the model."""
    texts = [f.read_text(encoding="utf-8", errors="replace") for f in sorted(folder.glob("*.talaupdate"))
             if f.stat().st_size < 100_000] if folder.is_dir() else []
    if not texts:
        raise UpdateProblem("Aucune mise à jour TALA dans ce dossier : il doit contenir un fichier .talaupdate.")
    announced = [announce(text) for text in texts]
    newest = [max((m for m in announced if m.kind is kind), key=lambda m: numbers(m.version), default=None)
              for kind in KINDS]
    return [(manifest, _copy_from(folder, manifest)) for manifest in newest if manifest]


def _copy_from(folder: Path, manifest: Manifest) -> list[str]:
    copied = []
    for system, file in manifest.files.items():
        if (folder / file.name).is_file():
            try:
                store.receive(manifest, file, store.from_path(folder / file.name))
            except (CannotReceive, OSError) as exc:
                raise UpdateProblem(str(exc) if isinstance(exc, CannotReceive) else "La clé USB n'a pas pu être lue.") \
                    from exc
            copied.append(system)
    return copied


def start(find_url: FindUrl) -> None:
    """In the background, where updates come from the internet."""
    downloads.start(lambda: _download_what_is_missing(find_url))


def _download_what_is_missing(find_url: FindUrl) -> None:
    for kind in KINDS:
        update, manifest = known(kind)
        store.keep_only(manifest, kind)
        if manifest is None or not update.approved_by:
            continue
        for system in update.systems:
            if system in manifest.files and not is_here(system):
                download(system, find_url)
