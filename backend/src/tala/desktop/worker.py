"""The Celery worker of the desktop app: it holds the model and analyses the exams that wait in Redis."""
from __future__ import annotations

from celery.signals import worker_ready

from tala.api import container, queue

READY = "tala:worker-ready"


def run() -> None:
    container.use_cases()  # loads the model; if it fails, everything stops
    worker_ready.connect(lambda **_: queue.connection().set(READY, 1), weak=False)
    # "solo": analyse in this process. Celery's usual way, a process that copies itself, does not exist on Windows.
    queue.app.worker_main(["worker", "--pool", "solo", "--loglevel", "INFO", "--without-gossip", "--without-mingle"])
