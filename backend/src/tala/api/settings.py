"""Django settings. Paths to the model and data are not here: see tala.shared.config.

There is no database, session or account yet. They come with authentication: define the project's own user model
BEFORE the first migration, because Django makes it hard to change afterwards.
"""
import os

from django.core.management.utils import get_random_secret_key

# Signs nothing yet, so a new key at each start is harmless. With sessions it will have to be set and kept.
SECRET_KEY = os.environ.get("TALA_SECRET_KEY") or get_random_secret_key()
DEBUG = os.environ.get("TALA_DEBUG") == "1"
# The names or addresses clients may use for this server, e.g. TALA_ALLOWED_HOSTS=192.168.1.20,tala.hopital.cd
ALLOWED_HOSTS = ["127.0.0.1", "localhost", *filter(None, os.environ.get("TALA_ALLOWED_HOSTS", "").split(","))]

ROOT_URLCONF = "tala.api.urls"
ASGI_APPLICATION = "tala.api.asgi.application"
INSTALLED_APPS = ["rest_framework"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",  # this is what enforces ALLOWED_HOSTS
]
APPEND_SLASH = False
USE_TZ = True
TIME_ZONE = os.environ.get("TALA_TIME_ZONE", "Africa/Kinshasa")  # for the logs

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.MultiPartParser", "rest_framework.parsers.JSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "tala.api.errors.handle",
}

# Uploads stay in memory: patient images must not be left in temporary files on disk. Django would otherwise write
# anything above 2.5 MB to one.
MAX_FILE_BYTES = 150 * 1024 * 1024
MAX_REQUEST_BYTES = 4 * MAX_FILE_BYTES + 1024 * 1024
FILE_UPLOAD_HANDLERS = ["django.core.files.uploadhandler.MemoryFileUploadHandler"]
FILE_UPLOAD_MAX_MEMORY_SIZE = MAX_REQUEST_BYTES

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"line": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "line"}},
    "loggers": {
        "tala": {"handlers": ["console"], "level": "INFO"},
        "django": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "django.request": {"level": "ERROR"},  # uvicorn already logs each refused request
    },
}
