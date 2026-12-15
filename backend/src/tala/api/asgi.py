"""What `make run` serves. Loads the model first, so a missing file stops the server instead of the first analysis."""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tala.api.settings")
application = get_asgi_application()

from tala.api.container import use_cases  # noqa: E402  (after Django has set up logging)

use_cases()
