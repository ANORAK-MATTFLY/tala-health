import os

import django

os.environ["DJANGO_SETTINGS_MODULE"] = "tala.api.settings"
django.setup()


import pytest  # noqa: E402
from django.db import transaction  # noqa: E402
from django.test import override_settings  # noqa: E402
from django.test.utils import setup_databases, teardown_databases  # noqa: E402


@pytest.fixture(scope="session")
def _database():
    config = setup_databases(verbosity=0, interactive=False)  # in memory: never the real one
    yield
    teardown_databases(config, verbosity=0)


@pytest.fixture
def db(_database):
    """An empty database for each test."""
    with transaction.atomic():
        yield
        transaction.set_rollback(True)


@pytest.fixture
def settings_override():
    active = []

    def apply(**values):
        override = override_settings(**values)
        override.enable()
        active.append(override)

    yield apply
    for override in reversed(active):
        override.disable()


@pytest.fixture(autouse=True)
def _exam_key(tmp_path, settings_override):
    """Each test has its own key for the history, never the one of a real database."""
    from tala.exams import protection

    settings_override(EXAMS_KEY=tmp_path / "test.sqlite3.key")
    protection._boxes.clear()
    yield
    protection._boxes.clear()
