"""Django settings. Paths to the model and data are not here: see tala.shared.config.

The database holds accounts, their open sessions, the access log (tala.accounts), the history of exams with the
patient's details encrypted (tala.exams), and what waits to be sent to TALA Central (tala.central): figures of exams
without the patient, and anonymised images that the doctor chose to share. Images are never kept.
"""
from django.core.management.utils import get_random_secret_key

from tala.shared.config import ServerConfig
from tala.updates.installed_model import describe

config = ServerConfig.from_env()

# Signs nothing (login tokens are random and kept in the database), so a new key at each start is harmless.
SECRET_KEY = config.secret_key or get_random_secret_key()
DEBUG = config.debug
# The names or addresses clients may use for this server, e.g. TALA_ALLOWED_HOSTS=192.168.1.20,tala.hopital.cd
ALLOWED_HOSTS = ["127.0.0.1", "localhost", *config.allowed_hosts]

# Set by tala.desktop: the server runs inside the desktop app, for this computer only. Its user may then create
# the first account from the app; elsewhere only an administrator can (create_account).
STANDALONE = config.standalone

# This process is the hospital server: accounts only, for the computers of a hospital (tala.hospital_server).
IS_HOSPITAL_SERVER = config.is_hospital_server

# On a computer connected to a hospital server: its address ("192.168.1.20:8443") and code. Logins are checked there
# (tala.hospital_link); images are still analysed here.
HOSPITAL_SERVER = config.hospital_server
HOSPITAL_SERVER_CODE = config.hospital_server_code

# Checks the licences of hospitals that never connected to TALA Central (tala.central): the key shown by its
# `pnpm licence-key`, base64. The others receive it when they connect.
LICENCE_PUBLIC_KEY = config.licence_public_key

# Updates (tala.updates): who may sign them, and where the installers wait.
UPDATE_PUBLIC_KEY = config.update_public_key
UPDATES_DIR = config.updates_dir

# The model in use, which has its own versions (tala.updates.installed_model). Both are empty for `make run`, which uses
# the files of the repository, and on the hospital server, which has no model.
MODEL_VERSION = describe(config.model_dir)["version"] if config.model_dir else ""
MODELS_DIR = config.model_dir.parent if config.model_dir else None

# Analyses go through this queue to a worker (tala.api.queue). Set by tala.desktop; without it (`make run`), the
# server analyses the images itself.
REDIS_URL = config.redis_url

ROOT_URLCONF = "tala.api.hospital_server_urls" if IS_HOSPITAL_SERVER else "tala.api.urls"
ASGI_APPLICATION = "tala.api.asgi.application"
INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth", "rest_framework", "tala.accounts",
                  "tala.central", "tala.updates", "tala.exams"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",  # this is what enforces ALLOWED_HOSTS
    *(["tala.hospital_link.versions.refuse_old_computers"] if IS_HOSPITAL_SERVER else []),
]
APPEND_SLASH = False
USE_TZ = True
TIME_ZONE = config.time_zone  # for the logs

# The hospital server starts its own PostgreSQL (tala.hospital_server.database). A computer needs no more than a file.
if config.postgres_port:
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "HOST": "127.0.0.1",
                             "PORT": config.postgres_port, "NAME": "tala", "USER": "tala",
                             "PASSWORD": config.postgres_password}}
else:
    # A deleted exam leaves nothing in the file: its place is written over.
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": config.database,
                             "OPTIONS": {"init_command": "PRAGMA secure_delete = ON;"}}}

# This computer's folder: its identifier for TALA Central (tala.central.computer) is there.
DATA_DIR = config.database.parent

# The key of the exam history (tala.exams.protection), next to the database.
EXAMS_KEY = config.exams_key or config.database.with_name(config.database.name + ".key")

# This program's own log, which an administrator may add to a request for help. None under `make run`.
LOG_FILE = config.log_file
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
