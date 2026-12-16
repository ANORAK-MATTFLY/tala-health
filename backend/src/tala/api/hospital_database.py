"""The hospital server's own PostgreSQL: in its package, started and stopped with it, reachable from this computer only.

Nothing to install or administer. Its files are in the server's data folder.
"""
from __future__ import annotations

import contextlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
from pathlib import Path

from tala.shared.config import REPO_ROOT
from tala.shared.log_file import shorten

USER = DATABASE = "tala"
PASSWORD_FILE = "postgres.password"
READY_FILE = "postgres.json"  # its port, once it can be used


def program(name: str) -> str:
    """From the package; otherwise (development) PostgreSQL as installed on this computer."""
    folders = [Path(os.environ["TALA_POSTGRES_BIN"])] if "TALA_POSTGRES_BIN" in os.environ else []
    folders.append(REPO_ROOT / "artifacts" / "postgres" / "bin")
    for pattern in ("/opt/homebrew/opt/postgresql@*/bin", "/usr/lib/postgresql/*/bin"):
        folders += sorted(Path("/").glob(pattern[1:]), reverse=True)
    file = f"{name}.exe" if sys.platform == "win32" else name
    for folder in folders:
        if (folder / file).is_file():
            return str(folder / file)
    found = shutil.which(name)
    if found is None:
        raise SystemExit(f"PostgreSQL is missing: {name} not found")
    return found


def execute(name: str, *args: str | Path, **options) -> subprocess.CompletedProcess:
    """One of PostgreSQL's programs, on this server's behalf."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.run([program(name), *map(str, args)], stdin=subprocess.DEVNULL, creationflags=flags,
                          env={**os.environ, "LC_ALL": "C", **options.pop("env", {})}, **options)


def write_private(path: Path, text: str) -> None:
    """In one step, and for this user only (on Windows, the folder has the permissions)."""
    partial = path.with_name(path.name + ".partial")
    partial.unlink(missing_ok=True)
    with open(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        file.write(text)
    partial.replace(path)


def _create(folder: Path) -> None:
    partial = folder / "postgres.partial"  # so that an interrupted start leaves nothing half made
    shutil.rmtree(partial, ignore_errors=True)
    password = folder / PASSWORD_FILE
    write_private(password, secrets.token_hex(32))
    done = execute("initdb", "--pgdata", partial, "--username", USER, "--pwfile", password, "--auth", "scram-sha-256",
                   "--encoding", "UTF8", "--locale", "C", "--no-instructions", capture_output=True, text=True,
                   errors="replace")
    if done.returncode != 0:
        raise RuntimeError(f"initdb: {done.stdout}{done.stderr}")
    with open(partial / "postgresql.conf", "a", encoding="utf-8") as file:
        file.write("\ninclude 'tala.conf'\n")
    partial.rename(folder / "postgres")


def start(folder: Path) -> int:
    """Returns its port. It is ready for use only once `announce` is called."""
    (folder / READY_FILE).unlink(missing_ok=True)
    data, log = folder / "postgres", folder / "postgres.log"
    if not (data / "PG_VERSION").exists():
        _create(folder)
    if (data / "postmaster.pid").exists():
        stop(folder)  # left running by a server that was killed
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    (data / "tala.conf").write_text(
        f"listen_addresses = '127.0.0.1'\nport = {port}\nunix_socket_directories = ''\nmax_connections = 30\n",
        encoding="utf-8")
    shorten(log)
    # No pipe: PostgreSQL would inherit it, and we would wait for its end.
    done = execute("pg_ctl", "start", "--wait", "--timeout", "120", "--pgdata", data, "--log", log,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if done.returncode != 0:
        raise RuntimeError(f"PostgreSQL did not start: see {log}")
    with connect(folder, port, "postgres") as connection:
        if not connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", [DATABASE]).fetchone():
            connection.execute(f"CREATE DATABASE {DATABASE}")
    return port


def stop(folder: Path) -> None:
    execute("pg_ctl", "stop", "--mode", "fast", "--wait", "--timeout", "30", "--pgdata", folder / "postgres",
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def announce(folder: Path, port: int) -> None:
    write_private(folder / READY_FILE, json.dumps({"port": port}))


def password(folder: Path) -> str:
    return (folder / PASSWORD_FILE).read_text(encoding="utf-8")


def connect(folder: Path, port: int, database: str = DATABASE):
    import psycopg

    return psycopg.connect(host="127.0.0.1", port=port, user=USER, password=password(folder), dbname=database,
                           autocommit=True, connect_timeout=5)


def port_in_use(folder: Path) -> int | None:
    """The port of this server's PostgreSQL, when it can be used now."""
    import psycopg

    with contextlib.suppress(OSError, ValueError, psycopg.OperationalError):
        port = json.loads((folder / READY_FILE).read_text(encoding="utf-8"))["port"]
        connect(folder, port).close()
        return port
    return None
