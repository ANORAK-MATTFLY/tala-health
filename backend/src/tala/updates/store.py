"""Installers on this computer's disk. A file has its final name only once complete and with the right fingerprint."""
from __future__ import annotations

import contextlib
import hashlib
import shutil
import ssl
import urllib.request
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from django.conf import settings

from tala.updates.manifest import APP, MODEL, File, Kind, Manifest

PIECE = 1024 * 1024
Source = Callable[[int], Iterable[bytes]]  # the content from this position on


class CannotReceive(Exception):
    """With a message in French for the user."""


def path(manifest: Manifest, file: File) -> Path:
    return Path(settings.UPDATES_DIR) / manifest.folder / file.name


def _partial(target: Path) -> Path:
    return target.with_name(target.name + ".partial")


def received(manifest: Manifest, file: File) -> int:
    """Bytes already here; all of them only when the file can be used."""
    target = path(manifest, file)
    for candidate in (target, _partial(target)):
        with contextlib.suppress(OSError):
            return candidate.stat().st_size
    return 0


def is_complete(manifest: Manifest, file: File) -> bool:
    target = path(manifest, file)
    return target.is_file() and target.stat().st_size == file.size


def is_genuine(target: Path, file: File) -> bool:
    with open(target, "rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest() == file.sha256


def receive(manifest: Manifest, file: File, source: Source) -> Path:
    """Continues where it stopped. Errors of `source` go through: what was received stays, for the next try."""
    target = path(manifest, file)
    if is_complete(manifest, file):
        return target
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    partial = _partial(target)
    done = partial.stat().st_size if partial.exists() else 0
    if done > file.size:
        partial.unlink()
        done = 0
    if shutil.disk_usage(target.parent).free < (file.size - done) + 200 * PIECE:
        raise CannotReceive("Il n'y a pas assez de place sur le disque pour la mise à jour.")
    if done < file.size:
        with open(partial, "ab") as output:
            for piece in source(done):
                done += len(piece)
                if done > file.size:
                    break
                output.write(piece)
    if done < file.size:
        raise ConnectionError("the connection was cut")
    if not is_genuine(partial, file):
        partial.unlink()
        raise CannotReceive("Le fichier reçu n'est pas celui de l'équipe TALA : il a été supprimé.")
    partial.replace(target)
    return target


def from_url(url: str) -> Source:
    def read(start: int) -> Iterator[bytes]:
        import certifi  # the packaged server finds no certificates on macOS

        context = ssl.create_default_context(cafile=certifi.where())
        context.load_default_certs()
        request = urllib.request.Request(url, headers={"Range": f"bytes={start}-"} if start else {})
        with urllib.request.urlopen(request, timeout=60, context=context) as response:
            if start and response.status != 206:  # this server always starts from the beginning: leave out what we have
                while start > 0:
                    start -= len(response.read(min(PIECE, start)) or _cut())
            while piece := response.read(PIECE):
                yield piece

    return read


def from_path(origin: Path) -> Source:
    def read(start: int) -> Iterator[bytes]:
        with open(origin, "rb") as content:
            content.seek(start)
            while piece := content.read(PIECE):
                yield piece

    return read


def _cut() -> bytes:
    raise ConnectionError("the connection was cut")


def keep_only(manifest: Manifest | None, kind: Kind = APP) -> None:
    """Deletes the files of the other versions of this kind."""
    with contextlib.suppress(OSError):
        for folder in Path(settings.UPDATES_DIR).iterdir():
            of_a_model = folder.name.startswith(f"{MODEL.name}-")
            if of_a_model == (kind is MODEL) and (manifest is None or folder.name != manifest.folder):
                shutil.rmtree(folder, ignore_errors=True)
