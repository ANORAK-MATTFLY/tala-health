"""What `make run` serves. Loads the model first, so a missing file stops the server instead of the first analysis.
With a queue, only the worker loads it (standalone.py)."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tala.api.settings")
application = get_asgi_application()

from django.conf import settings  # noqa: E402

from tala.api.container import use_cases  # noqa: E402  (after Django has set up logging)

if not settings.REDIS_URL:
    use_cases()
