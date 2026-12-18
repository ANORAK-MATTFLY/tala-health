"""The web server inside the desktop app. Started by main.py, after Redis and the worker."""
from __future__ import annotations

import contextlib
import json
import logging
import socket
import subprocess
import time
from pathlib import Path

import uvicorn
from django.conf import settings
from django.core.management import call_command
from redis.exceptions import RedisError

from tala.accounts.models import Account
from tala.api import queue
from tala.api.asgi import application
from tala.central import service as central
from tala.desktop import programs, worker
from tala.hospital_link import exams as shared_history
from tala.hospital_link import service as hospital_link
from tala.updates import before_update
from tala.updates import service as updates
from tala.updates.installed_model import Models


def serve(ready_file: Path, running: list[subprocess.Popen]) -> None:
    if before_update.will_convert():
        before_update.copy_database(Path(settings.DATABASES["default"]["NAME"]))
    call_command("migrate", verbosity=0)
    models = Models(settings.MODELS_DIR) if settings.MODELS_DIR else None
    try:
        _wait_for_worker(running)
    except SystemExit:
        if models:
            models.refuse(settings.MODEL_VERSION)  # if it was a new one: the next start uses the one before
        raise
    if models:
        models.loaded(settings.MODEL_VERSION)
    if settings.HOSPITAL_SERVER:
        central.start(relay=hospital_link.relay)
        shared_history.start()
    else:
        central.start(status=lambda: {"accounts": Account.objects.filter(is_active=True).count(),
                                      **central.this_computer()})
        updates.start(central.update_url)
    programs.stop_if_one_stops(running)
    setup_needed = not settings.HOSPITAL_SERVER and not Account.objects.exists()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()  # from here on, connections wait for uvicorn instead of being refused
        ready = {"url": f"http://127.0.0.1:{sock.getsockname()[1]}", "setup_needed": setup_needed}
        partial = ready_file.with_suffix(".partial")
        partial.write_text(json.dumps(ready), encoding="utf-8")
        partial.replace(ready_file)  # in one step: the app never reads half a file
        logging.getLogger("tala").info("Ready on %s", ready["url"])
        uvicorn.Server(uvicorn.Config(application, lifespan="off")).run(sockets=[sock])


def _wait_for_worker(running: list[subprocess.Popen]) -> None:
    while all(p.poll() is None for p in running):
        with contextlib.suppress(RedisError):  # still starting
            if queue.connection().exists(worker.READY):
                return
        time.sleep(0.2)
    raise SystemExit("Redis or the worker stopped while starting")
