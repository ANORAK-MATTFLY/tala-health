"""Backups of the hospital server: its database and its certificate, in one encrypted file a day.

They can be read only with the backup code, which the administrator writes down: without it, a lost server cannot be
restored. Copies on another disk are made when the administrator has chosen a folder for them.

The history of exams (tala.exams) is in its own part of each backup, with its key: an exam deleted for good is removed
from every backup that can be reached (`forget`), and again from any backup that is restored.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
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
# {"copy_to": folder, "problem": the last one, "to_clean": copies still holding deleted exams}
STATE_FILE = "backup.json"
EXAMS_KEY = "exams.key"  # of the history, protected for this computer
FORGOTTEN_FILE = "deleted-exams.txt"  # references of the exams deleted for good; a restore never replaces it
EXAMS = "exams.jsonl"  # the history, in a backup
# Every column of exams_exam (tala.exams.models): a new one goes here too, with its value for older backups.
COLUMNS = ("id", "at", "analysed_by", "computer", "model", "model_version", "threshold", "app_version", "summary",
           "sealed_result", "sealed_patient", "on_server", "study", "outcome", "outcome_by", "outcome_at")
SINCE = {"study": "", "outcome": {}, "outcome_by": "", "outcome_at": None}  # missing from backups of v1.3.0 and older
JSON_COLUMNS = ("summary", "outcome")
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
    # The exams apart, so that one can be removed later without restoring the whole database.
    dump = execute("pg_dump", "--format", "custom", "--no-owner", "--exclude-table-data", "exams_exam", "--host",
                   "127.0.0.1", "--port", str(port), "--username", USER, DATABASE,
                   env={"PGPASSWORD": database.password(folder)}, capture_output=True)
    if dump.returncode != 0:
        raise BackupProblem(f"La sauvegarde a échoué : {dump.stderr.decode(errors='replace').strip()}")
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("database", dump.stdout)
        archive.writestr(CERTIFICATE, (folder / CERTIFICATE).read_bytes())
        archive.writestr(EXAMS, _exams(folder, port))
        if (folder / EXAMS_KEY).exists():
            from tala.exams import protection

            archive.writestr(EXAMS_KEY, protection.read_key(folder / EXAMS_KEY))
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
            names = archive.namelist()  # older backups have no history
            history = archive.read(EXAMS) if EXAMS in names else b""
            key = archive.read(EXAMS_KEY) if EXAMS_KEY in names else None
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
            _put_back(folder, port, incoming, history)
            connection.execute(f"DROP DATABASE {DATABASE} WITH (FORCE)")
            connection.execute(f"ALTER DATABASE {incoming} RENAME TO {DATABASE}")
    finally:
        dump_file.unlink(missing_ok=True)
    if key is not None:
        from tala.exams import protection

        protection.write_key(folder / EXAMS_KEY, key, machine=True)
    write_private(folder / CODE_FILE, re.sub(r"[^A-Z0-9]", "", backup_code.upper()))
    # Last: the server sees that it was written, even if it is the same, and starts again to convert an older database.
    write_private(folder / CERTIFICATE, certificate)


# --- The history of exams

def _exams(folder: Path, port: int) -> bytes:
    """One exam per line. b"" before the history existed."""
    with database.connect(folder, port) as connection:
        if connection.execute("SELECT to_regclass('exams_exam')").fetchone()[0] is None:
            return b""
        # Only those it has: before an update converts it, the database is the older version's.
        present = {name for (name,) in connection.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'exams_exam'")}
        columns = [c for c in COLUMNS if c in present]
        rows = connection.execute(f"SELECT {', '.join(columns)} FROM exams_exam").fetchall()
    lines = []
    for row in rows:
        values = dict(zip(columns, row, strict=True))
        for name in ("at", "outcome_at"):
            if values.get(name):
                values[name] = values[name].isoformat()
        for name in ("sealed_result", "sealed_patient"):
            values[name] = base64.b64encode(bytes(values[name])).decode()
        lines.append(json.dumps(values))
    return "\n".join(lines).encode()


def _put_back(folder: Path, port: int, restored: str, history: bytes) -> None:
    """Into the database being restored: its exams, without those deleted since."""
    forgotten = _forgotten(folder)
    with database.connect(folder, port, restored) as connection:
        if connection.execute("SELECT to_regclass('exams_exam')").fetchone()[0] is None:
            return
        # Those of the restored database, an older version's when the backup is older: the server then converts it.
        present = {name for (name,) in connection.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'exams_exam'")}
        columns = [c for c in COLUMNS if c in present]
        for line in filter(None, history.decode().split("\n")):
            values = {**SINCE, **json.loads(line)}
            if values["id"] in forgotten:
                continue
            for name in ("sealed_result", "sealed_patient"):
                values[name] = base64.b64decode(values[name])
            for name in JSON_COLUMNS:
                values[name] = json.dumps(values[name])
            connection.execute(f"INSERT INTO exams_exam ({', '.join(columns)}) VALUES "
                               f"({', '.join(['%s'] * len(columns))})", [values[c] for c in columns])
        connection.execute("INSERT INTO exams_forgotten (exam, at) SELECT unnest(%s::text[]), now() "
                           "ON CONFLICT (exam) DO NOTHING", [sorted(forgotten)])
        # Computers follow deletions by number: a restored list must go on after the numbers they have seen.
        connection.execute("SELECT setval('exams_forgotten_id_seq', "
                           "(SELECT COALESCE(MAX(id), 0) FROM exams_forgotten) + 1000000)")


def _forgotten(folder: Path) -> set[str]:
    with contextlib.suppress(OSError):
        return set(filter(None, (folder / FORGOTTEN_FILE).read_text(encoding="ascii").split()))
    return set()


def forget(folder: Path, ids: list[str]) -> None:
    """Exams deleted for good: never restored again, and removed from the backups."""
    with open(folder / FORGOTTEN_FILE, "a", encoding="ascii") as file:
        file.write("".join(f"{i}\n" for i in ids))
    clean(folder)


def clean(folder: Path) -> None:
    """Removes the deleted exams from every backup, here and in the copy folder. What cannot be reached now is tried
    again with the next daily backup, and the menu says so."""
    forgotten, cipher, left = _forgotten(folder), _cipher(code(folder)), []
    target = state(folder).get("copy_to")
    copies = sorted(Path(target).glob(f"*{SUFFIX}")) if target and Path(target).is_dir() else []
    for file in [*existing(folder), *copies]:
        try:
            _without(file, forgotten, cipher)
        except (OSError, zipfile.BadZipFile) as exc:
            left.append(f"{file.name}: {exc}")
    if target and not Path(target).is_dir():
        left.append(target)
    _set_state(folder, to_clean=len(left))


def _without(file: Path, forgotten: set[str], cipher) -> None:
    from cryptography.fernet import InvalidToken

    try:
        content = cipher.decrypt(file.read_bytes())
    except InvalidToken:
        return  # made with another backup code: it cannot be read here either
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        if EXAMS not in archive.namelist():
            return
        lines = archive.read(EXAMS).decode().split("\n")
        kept = [line for line in lines if line and json.loads(line)["id"] not in forgotten]
        if len(kept) == len([line for line in lines if line]):
            return
        rewritten = io.BytesIO()
        with zipfile.ZipFile(rewritten, "w") as output:
            for name in archive.namelist():
                output.writestr(name, "\n".join(kept).encode() if name == EXAMS else archive.read(name))
    before = file.stat()
    partial = file.with_name(file.name + ".partial")
    partial.write_bytes(cipher.encrypt(rewritten.getvalue()))
    os.utime(partial, (before.st_atime, before.st_mtime))  # its date says when it was made
    partial.replace(file)

