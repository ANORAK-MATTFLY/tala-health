"""The Celery workers of the desktop app: they hold the models and analyse the exams that wait in Redis. One for
mammograms and, where its model is installed, one for chest CT scans."""
from __future__ import annotations

from celery.signals import worker_ready

from tala.api import container, queue

READY = "tala:worker-ready"


def run() -> None:
    container.use_cases()  # loads the model; if it fails, everything stops
    worker_ready.connect(lambda **_: queue.connection().set(READY, 1), weak=False)
    _work()


def run_chest() -> None:
    """Its model is loaded at the first scan, so the app does not wait for it to start."""
    _work("--queues", queue.CHEST_QUEUE, "--hostname", "chest@%h")


def _work(*options: str) -> None:
    # "solo": analyse in this process. Celery's usual way, a process that copies itself, does not exist on Windows.
    queue.app.worker_main(["worker", "--pool", "solo", "--loglevel", "INFO", "--without-gossip", "--without-mingle",
                           *options])
