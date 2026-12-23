"""The hospital server (packaging/tala_hospital_server.spec): one for the computers of a hospital, on its own network.

    tala-hospital-server            the administrator's menu: address and code, accounts, log, backups
    tala-hospital-server prepare    create the certificate and the backup code, when missing
    tala-hospital-server run        serve, until stopped
    tala-hospital-server backup     make a backup now, while it runs: the installer of a new version does it first

It holds the accounts and the access log, in its own PostgreSQL (database.py), and backs them up every day (backup.py).
It has no model: each computer analyses its own images, and they are never sent here.
The menu changes nothing until the server is running: only `run` starts PostgreSQL. Everything is in `data_dir()`.

menu.py and server.py use Django, so they are imported here only after `use_django`.
"""
from __future__ import annotations

import argparse
import contextlib
import logging
import os
import signal
import sys
import time
from pathlib import Path

from tala.hospital_server import backup, database
from tala.hospital_server.backup import EXAMS_KEY
from tala.hospital_server.identity import CERTIFICATE, create_certificate
from tala.shared import config
from tala.shared.log_file import log_to, shorten
from tala.updates import before_update

PORT = 8443


def data_dir() -> Path:
    """For the computer, not a user. On Windows, the installer lets only administrators and the server read it."""
    if sys.platform == "win32":
        return Path(os.environ["PROGRAMDATA"]) / "TALA Health Server"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TALA Health Server"
    return Path("/var/lib/tala-hospital-server")


def prepare(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not (folder / CERTIFICATE).exists():
        create_certificate(folder / CERTIFICATE)
    backup.prepare(folder)


def use_django(folder: Path, postgres_port: int) -> None:
    import django

    config.export(
        is_hospital_server=True,
        postgres_port=postgres_port,
        postgres_password=database.password(folder),
        updates_dir=folder / "updates",
        log_file=folder / "server.log",
        exams_key=folder / EXAMS_KEY,
        # Any address: the code identifies the server, and the one given by the network may change.
        allowed_hosts=("*",),
    )
    django.setup()


def run(folder: Path, port: int) -> None:
    # uvicorn ends the program with the signal it received: without this, PostgreSQL would be left running.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    postgres_port = database.start(folder)
    try:
        use_django(folder, postgres_port)
        from tala.hospital_server import server

        server.serve(folder, port, postgres_port)
    finally:
        database.stop(folder)


def open_menu(folder: Path, port: int) -> None:
    print("Serveur TALA Health de l'hôpital\n")
    postgres_port = _wait_for_server(folder)
    if postgres_port is None:
        print("Le serveur n'a pas démarré. Redémarrez cet ordinateur. Si cela continue, envoyez le fichier\n"
              f"{folder / 'server.log'} à la personne qui vous a donné ce programme.")
        with contextlib.suppress(EOFError, KeyboardInterrupt):
            input("\nAppuyez sur Entrée pour fermer.")
        raise SystemExit(1)
    use_django(folder, postgres_port)
    from tala.hospital_server import menu

    menu.show(folder, port, postgres_port)


def _wait_for_server(folder: Path) -> int | None:
    """The port of its PostgreSQL. The first start takes a while: PostgreSQL creates its files."""
    deadline = time.time() + 120
    port = database.port_in_use(folder)
    if port is None:
        print("Le serveur démarre...\n", flush=True)
    while port is None and time.time() < deadline:
        time.sleep(1)
        port = database.port_in_use(folder)
    return port


def _restarted_as_administrator() -> bool:
    """Windows: the accounts are closed to other users, so ask for the rights (its usual question) in a new window."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    import ctypes

    if ctypes.windll.shell32.IsUserAnAdmin():
        return False
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, None, None, 1)
    return True


def _back_up_now(folder: Path) -> None:
    postgres_port = database.port_in_use(folder)
    if postgres_port is None:
        raise SystemExit("The server is not running")
    print(backup.create(folder, postgres_port, before_update.LABEL))


def _prepare_and_run(folder: Path, port: int) -> None:
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    shorten(folder / "server.log")
    log_to(folder / "server.log")
    prepare(folder)
    try:
        run(folder, port)
    except Exception:
        logging.getLogger("tala").exception("Stopped")
        raise SystemExit(1) from None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="tala-hospital-server")
    parser.add_argument("command", nargs="?", choices=["menu", "prepare", "run", "backup"], default="menu")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    folder = args.data_dir or data_dir()

    if args.command == "run":
        _prepare_and_run(folder, args.port)
    elif args.command == "prepare":
        prepare(folder)
    elif args.command == "backup":
        _back_up_now(folder)
    elif args.data_dir or not _restarted_as_administrator():
        open_menu(folder, args.port)


if __name__ == "__main__":
    main()
