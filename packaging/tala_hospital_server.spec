# The hospital server as a folder that runs without Python or Docker. Build: make hospital-server-bundle
# It holds accounts only: no model, no weights, and none of the libraries they need. On Windows, PostgreSQL is inside.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

REPO = Path(SPECPATH).parent

hiddenimports = [
    *collect_submodules("tala.accounts"),  # Django finds its migrations and commands by name
    "tala.api.authentication",
    "tala.api.hospital_server_urls",
    "tala.api.settings",
    "django.db.backends.postgresql.base",
    "psycopg_binary",
    *collect_submodules("rest_framework", filter=lambda name: ".templatetags" not in name),
]
datas = [(str(REPO / "packaging/hospital_server/NOTICE.txt"), "licences")]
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
    excludes=["torch", "torchvision", "cv2", "scipy", "pydicom", "mammofm", "celery", "kombu", "redis", "transformers",
              "tala.breast.infrastructure.mammo_clip", "tala.breast.infrastructure.decoders", "tala.api.queue",
              "tkinter"],
)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="tala-hospital-server", console=True)
COLLECT(exe, a.binaries, a.datas, name="tala-hospital-server")
