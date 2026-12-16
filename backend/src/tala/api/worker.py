"""The worker of a shared server: analyses the exams of the queue (see queue.py). `celery -A tala.api.worker worker`"""
import os

import django
from celery.signals import worker_process_init

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tala.api.settings")
django.setup()

from tala.api.container import use_cases  # noqa: E402  (after Django is set up)
from tala.api.queue import app  # noqa: E402, F401  (Celery looks for it here)


@worker_process_init.connect
def load_model(**_) -> None:
    """Before the first exam, and in the process that analyses: PyTorch does not survive being copied to another one."""
    use_cases()
