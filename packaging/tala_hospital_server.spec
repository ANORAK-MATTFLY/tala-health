# The hospital server as a folder that runs without Python or Docker. Build: make hospital-server-bundle
# It holds accounts only: no model, no weights, and none of the libraries they need. On Windows, PostgreSQL is inside.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

sys.path.insert(0, SPECPATH)
from version import version_file

REPO = Path(SPECPATH).parent

hiddenimports = [
    *collect_submodules("tala.central"),
    *collect_submodules("tala.updates"),
    *collect_submodules("tala.accounts"),  # Django finds its migrations and commands by name
    *collect_submodules("tala.exams"),
    "tala.hospital_link.versions",  # Django middleware
    "tala.api.authentication",
    "tala.api.hospital_server_urls",
    "tala.api.settings",
    "django.db.backends.postgresql.base",
    "psycopg_binary",
    *collect_submodules("rest_framework", filter=lambda name: ".templatetags" not in name),
]
datas = [(str(REPO / "packaging/hospital_server/NOTICE.txt"), "licences"), (version_file(REPO), "."),
         (str(REPO / "backend/config/update_key.txt"), "backend/config"),
         (str(REPO / "client/assets/release_notes"), "client/assets/release_notes")]  # shown by its menu
if sys.platform == "win32":
    hiddenimports.append("tzdata")  # Windows has no time zone database
    datas += collect_data_files("tzdata")
    postgres = REPO / "artifacts/postgres"
    if not (postgres / "VERSION").is_file():
        raise SystemExit("Missing: artifacts/postgres. Run scripts/fetch_postgres.sh.")
    datas.append((str(postgres), "artifacts/postgres"))

a = Analysis(
    [str(REPO / "packaging/tala_hospital_server.py")],
    datas=datas,
    hiddenimports=hiddenimports,
    # Only used to analyse images: the API's code mentions them, but this server never loads them.
    excludes=["torch", "torchvision", "cv2", "scipy", "pydicom", "gdcm", "_gdcm", "mammofm", "celery", "kombu", "redis", "transformers",
              "tala.breast.infrastructure.mammo_clip", "tala.breast.infrastructure.decoders",
              "tala.breast.infrastructure.training_images", "tala.api.queue",
              "tkinter"],
)
# Its menu is in the Start menu: on Windows, the logo of TALA Health (scripts/make_icons.sh).
icon = [str(REPO / "packaging/tala-health.ico")] if sys.platform == "win32" else None
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="tala-hospital-server", console=True, icon=icon)
COLLECT(exe, a.binaries, a.datas, name="tala-hospital-server")
