"""Django settings. Paths to the model and data are not here: see tala.shared.config.

The database holds only accounts, their open sessions, the access log (tala.accounts), and what waits to be sent to TALA
Central (tala.central): figures of exams without the patient, and anonymised images that the doctor chose to share.
"""
import os

from django.core.management.utils import get_random_secret_key

from tala.shared.config import database_path, update_public_key, updates_dir

# Signs nothing (login tokens are random and kept in the database), so a new key at each start is harmless.
SECRET_KEY = os.environ.get("TALA_SECRET_KEY") or get_random_secret_key()
DEBUG = os.environ.get("TALA_DEBUG") == "1"
# The names or addresses clients may use for this server, e.g. TALA_ALLOWED_HOSTS=192.168.1.20,tala.hopital.cd
ALLOWED_HOSTS = ["127.0.0.1", "localhost", *filter(None, os.environ.get("TALA_ALLOWED_HOSTS", "").split(","))]

# Set by tala.api.standalone: the server runs inside the desktop app, for this computer only. Its user may then create
# the first account from the app; elsewhere only an administrator can (create_account).
STANDALONE = os.environ.get("TALA_STANDALONE") == "1"

# This process is the hospital server: accounts only, for the computers of a hospital (tala.api.hospital_server).
IS_HOSPITAL_SERVER = os.environ.get("TALA_IS_HOSPITAL_SERVER") == "1"

# On a computer connected to a hospital server: its address ("192.168.1.20:8443") and code. Logins are checked there
# (tala.api.hospital_link); images are still analysed here.
HOSPITAL_SERVER = os.environ.get("TALA_HOSPITAL_SERVER")
HOSPITAL_SERVER_CODE = os.environ.get("TALA_HOSPITAL_SERVER_CODE", "")

# Checks the licences of hospitals that never connected to TALA Central (tala.central): the key shown by its
# `pnpm licence-key`, base64. The others receive it when they connect.
LICENCE_PUBLIC_KEY = os.environ.get("TALA_LICENCE_PUBLIC_KEY", "")

# Updates (tala.updates): who may sign them, and where the installers wait.
UPDATE_PUBLIC_KEY = os.environ.get("TALA_UPDATE_PUBLIC_KEY") or update_public_key()
UPDATES_DIR = updates_dir()

# Analyses go through this queue to a worker (tala.api.queue). Set by tala.api.standalone; without it (`make run`), the
# server analyses the images itself.
REDIS_URL = os.environ.get("TALA_REDIS_URL")

ROOT_URLCONF = "tala.api.hospital_server_urls" if IS_HOSPITAL_SERVER else "tala.api.urls"
ASGI_APPLICATION = "tala.api.asgi.application"
INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "rest_framework", "tala.accounts",
                  "tala.central", "tala.updates"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",  # this is what enforces ALLOWED_HOSTS
    *(["tala.api.link_versions.refuse_old_computers"] if IS_HOSPITAL_SERVER else []),
]
APPEND_SLASH = False
USE_TZ = True
TIME_ZONE = os.environ.get("TALA_TIME_ZONE", "Africa/Kinshasa")  # for the logs

# The hospital server starts its own PostgreSQL (tala.api.hospital_database). A computer needs no more than a file.
if "TALA_POSTGRES_PORT" in os.environ:
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "HOST": "127.0.0.1",
                             "PORT": os.environ["TALA_POSTGRES_PORT"], "NAME": "tala", "USER": "tala",
                             "PASSWORD": os.environ["TALA_POSTGRES_PASSWORD"]}}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": database_path()}}
AUTH_USER_MODEL = "accounts.Account"
AUTH_PASSWORD_VALIDATORS = [{"NAME": "tala.accounts.validators.PinValidator"}]

# Closed by default: a new endpoint needs a login unless it says otherwise.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["tala.api.authentication.BearerAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "NUM_PROXIES": 0,  # ignore X-Forwarded-For, which a client could change to escape the login limit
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
