import os

import django

os.environ["DJANGO_SETTINGS_MODULE"] = "tala.api.settings"
django.setup()


import pytest  # noqa: E402
from django.test import override_settings  # noqa: E402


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
