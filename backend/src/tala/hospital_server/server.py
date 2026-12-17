"""What runs while the hospital server serves: the web server, the daily backup, TALA Central, updates and a watch.

Started by main.py once PostgreSQL runs and Django is set up.
"""
from __future__ import annotations

import logging
import os
import socket
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import uvicorn
from django.core.asgi import get_asgi_application
from django.core.management import call_command

import tala.api.hospital_server_urls  # noqa: F401  (Django would load it during the first login: too slow)
from tala.accounts.models import Account
from tala.central import service as central
from tala.exams import service as exams
from tala.hospital_server import backup, database
from tala.hospital_server.identity import CERTIFICATE
from tala.shared.background import Background
from tala.updates import before_update
from tala.updates import service as updates

BACKUP_CHECK_SECONDS = 600
log = logging.getLogger("tala")


def serve(folder: Path, port: int, postgres_port: int) -> None:
    _back_up_before_update(folder, postgres_port)
    call_command("migrate", verbosity=0)
    database.announce(folder, postgres_port)
    threading.Thread(target=_watch, args=(folder, postgres_port), daemon=True).start()
    central.start(status=lambda: _status(folder))
    updates.need("server")
    updates.start(central.update_url)
    exams.after_deletion.append(lambda ids: threading.Thread(target=backup.forget, args=(folder, ids)).start())
    Background(BACKUP_CHECK_SECONDS, "The backup failed").start(lambda: _back_up_when_due(folder, postgres_port))
    certificate = folder / CERTIFICATE
    uvicorn.run(get_asgi_application(), host="0.0.0.0", port=port, lifespan="off", ssl_certfile=certificate,
                ssl_keyfile=certificate)


def _back_up_before_update(folder: Path, postgres_port: int) -> None:
    """The installer has normally just made one. When this fails, the database is left as it is and the server stops."""
    made = backup.last(folder)
    just_made = made is not None and timedelta(0) <= datetime.now() - made < timedelta(hours=1)
    if before_update.will_convert() and not just_made:
        backup.create(folder, postgres_port, before_update.LABEL)


def _back_up_when_due(folder: Path, postgres_port: int) -> None:
    if backup.due(folder):
        log.info("Backed up to %s", backup.create(folder, postgres_port).name)
    if backup.state(folder).get("to_clean"):
        backup.clean(folder)  # a copy folder that could not be reached


def _status(folder: Path) -> dict:
    """For TALA Central: is this server well?"""
    made = backup.last(folder)
    problem = "late" if backup.late(folder) else backup.state(folder).get("problem", "")
    return {"accounts": Account.objects.filter(is_active=True).count(), "backup_problem": problem[:300],
            "last_backup": made.astimezone().isoformat() if made else None}


def _watch(folder: Path, postgres_port: int) -> None:
    """Stops everything, for Windows to start it again, when PostgreSQL has stopped or a backup was restored."""
    def written() -> tuple[int, int]:  # not its content: the same certificate comes back with an older database
        file = (folder / CERTIFICATE).stat()
        return file.st_mtime_ns, file.st_ino

    certificate, failures = written(), 0
    while failures < 3 and written() == certificate:
        time.sleep(5)
        try:
            socket.create_connection(("127.0.0.1", postgres_port), timeout=5).close()
            failures = 0
        except OSError:
            failures += 1
    log.error("PostgreSQL has stopped" if failures else "A backup was restored")
    database.stop(folder)
    os._exit(1)
