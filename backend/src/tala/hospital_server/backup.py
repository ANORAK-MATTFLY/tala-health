"""Backups of the hospital server: its database and its certificate, in one encrypted file a day.

They can be read only with the backup code, which the administrator writes down: without it, a lost server cannot be
restored. Copies on another disk are made when the administrator has chosen a folder for them.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import re
import secrets
import shutil
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from tala.hospital_server import database
from tala.hospital_server.database import DATABASE, USER, execute, write_private
from tala.hospital_server.identity import CERTIFICATE

CODE_FILE = "backup.code"
STATE_FILE = "backup.json"  # {"copy_to": folder, "problem": the last one}
SUFFIX = ".talabackup"
EVERY = timedelta(days=1)
KEPT = 30


class BackupProblem(Exception):
    """With a message in French for the administrator."""


def prepare(folder: Path) -> None:
    if not (folder / CODE_FILE).exists():
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"  # no 0, 1 or 8, which look like letters
        write_private(folder / CODE_FILE, "".join(secrets.choice(alphabet) for _ in range(25)))


def code(folder: Path) -> str:
    """As shown: 5 groups of 5."""
    return "-".join(re.findall(".{5}", (folder / CODE_FILE).read_text(encoding="utf-8")))


def _cipher(backup_code: str):
    from cryptography.fernet import Fernet

    letters = re.sub(r"[^A-Z0-9]", "", backup_code.upper())
    # 125 random bits: nobody can try them all, so a plain hash is enough.
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(letters.encode()).digest()))


def state(folder: Path) -> dict:
    with contextlib.suppress(OSError, ValueError):
        return json.loads((folder / STATE_FILE).read_text(encoding="utf-8"))
    return {}


def _set_state(folder: Path, **changes) -> None:
    write_private(folder / STATE_FILE, json.dumps({**state(folder), **changes}))


def copy_to(folder: Path, target: str) -> None:
    """Where to copy the backups from now on; "" for nowhere."""
    if target and not (Path(target).is_absolute() and Path(target).is_dir()):
        raise BackupProblem("Ce dossier n'existe pas. Indiquez son chemin complet.")
    _set_state(folder, copy_to=target, problem="")


def existing(folder: Path) -> list[Path]:
    """Newest first: their names start with their date."""
    return sorted((folder / "backups").glob(f"*{SUFFIX}"), reverse=True)


def last(folder: Path) -> datetime | None:
    files = existing(folder)
    return datetime.fromtimestamp(files[0].stat().st_mtime) if files else None


def due(folder: Path) -> bool:
    made = last(folder)
    # In the future: the clock was corrected since.
    return made is None or not timedelta(0) <= datetime.now() - made < EVERY


def late(folder: Path) -> bool:
    """For two days at least: the daily backup does not work."""
    made = last(folder)
    return made is not None and datetime.now() - made > 2 * EVERY


def create(folder: Path, port: int, label: str = "") -> Path:
    dump = execute("pg_dump", "--format", "custom", "--no-owner", "--host", "127.0.0.1", "--port", str(port),
                   "--username", USER, DATABASE, env={"PGPASSWORD": database.password(folder)},
                   capture_output=True)
    if dump.returncode != 0:
        raise BackupProblem(f"La sauvegarde a échoué : {dump.stderr.decode(errors='replace').strip()}")
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("database", dump.stdout)
        archive.writestr(CERTIFICATE, (folder / CERTIFICATE).read_bytes())
    backups = folder / "backups"
    backups.mkdir(exist_ok=True, mode=0o700)
    file = backups / f"tala-{datetime.now():%Y-%m-%d-%H%M%S}{f'-{label}' if label else ''}{SUFFIX}"
    partial = file.with_suffix(".partial")
    partial.write_bytes(_cipher(code(folder)).encrypt(content.getvalue()))
    partial.replace(file)
    for old in existing(folder)[KEPT:]:
        old.unlink()
    copy(folder, file)
    return file


def copy(folder: Path, file: Path) -> None:
    """On the other disk, if there is one. When it fails, the backup itself is still good: the menu says so."""
    target = state(folder).get("copy_to")
    if not target:
        return
    problem = ""
    try:
        partial = Path(target) / f"{file.name}.partial"
        shutil.copyfile(file, partial)
        partial.replace(Path(target) / file.name)
    except OSError as exc:
        problem = f"La copie dans {target} a échoué : {exc.strerror or exc}"
    _set_state(folder, problem=problem)


def restore(folder: Path, port: int, file: Path, backup_code: str) -> None:
    """Replaces the accounts and the certificate. Nothing is changed if the backup cannot be read."""
    from cryptography.fernet import InvalidToken

    try:
        with zipfile.ZipFile(io.BytesIO(_cipher(backup_code).decrypt(file.read_bytes()))) as archive:
            dump, certificate = archive.read("database"), archive.read(CERTIFICATE).decode("ascii")
    except OSError as exc:
        raise BackupProblem(f"Ce fichier ne peut pas être lu : {exc.strerror or exc}") from exc
    except (InvalidToken, zipfile.BadZipFile, KeyError) as exc:
        raise BackupProblem("Le code de sauvegarde est incorrect, ou le fichier est abîmé.") from exc

    create(folder, port)  # what is there now, in case this one was not the right one
    incoming, dump_file = "tala_restored", folder / "restored.dump"
    try:
        dump_file.write_bytes(dump)
        with database.connect(folder, port, "postgres") as connection:
            connection.execute(f"DROP DATABASE IF EXISTS {incoming}")
            connection.execute(f"CREATE DATABASE {incoming}")
            done = execute("pg_restore", "--exit-on-error", "--no-owner", "--host", "127.0.0.1", "--port", str(port),
                           "--username", USER, "--dbname", incoming, dump_file,
                           env={"PGPASSWORD": database.password(folder)}, capture_output=True)
            if done.returncode != 0:
                connection.execute(f"DROP DATABASE {incoming}")
                raise BackupProblem(f"La restauration a échoué : {done.stderr.decode(errors='replace').strip()}")
            connection.execute(f"DROP DATABASE {DATABASE} WITH (FORCE)")
            connection.execute(f"ALTER DATABASE {incoming} RENAME TO {DATABASE}")
    finally:
        dump_file.unlink(missing_ok=True)
    write_private(folder / CODE_FILE, re.sub(r"[^A-Z0-9]", "", backup_code.upper()))
    # Last: the server sees that it was written, even if it is the same, and starts again to convert an older database.
    write_private(folder / CERTIFICATE, certificate)
