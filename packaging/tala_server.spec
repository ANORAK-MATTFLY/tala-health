# The server as a folder that runs without Python, put inside the desktop app. Build: make server-bundle
# The files it reads are laid out as in the repository: see REPO_ROOT in backend/src/tala/shared/config.py.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

sys.path.insert(0, SPECPATH)
from version import version_file

REPO = Path(SPECPATH).parent
WEIGHTS = "artifacts/weights/mammo-clip-downstream/Models/Classifier/fine_tune"
MODULES = "third_party/Mammo-CLIP/src/codebase/breastclip/model/modules"

files = [
    "backend/config/models/mammo_clip_cancer.json",
    "backend/config/update_key.txt",
    # Loaded by path, not imported: see breast/infrastructure/mammo_clip.py.
    f"{MODULES}/efficientnet_custom.py",
    f"{MODULES}/efficient_net_custom_utils.py",
]
for task in ("cancer", "mass", "calcification"):
    found = [p.relative_to(REPO).as_posix() for p in (REPO / WEIGHTS / task).glob("*.pth")]
    if len(found) != 1:
        raise SystemExit(f"Expected one .pth in {WEIGHTS}/{task}, found {len(found)}. See docs/setup.md.")
    files += found
missing = [f for f in files if not (REPO / f).is_file()]
if missing:
    raise SystemExit("Missing: " + ", ".join(missing) + ". See docs/setup.md.")
datas = [(str(REPO / f), str(Path(f).parent)) for f in files]
datas.append((version_file(REPO), "."))

demo_cases = REPO / "artifacts/demo_cases"
if (demo_cases / "cases.json").is_file():
    datas.append((str(demo_cases), "artifacts/demo_cases"))
else:
    print("WARNING: no artifacts/demo_cases: the app will have no demo case.")

redis = REPO / "artifacts/redis"
if not (redis / "VERSION").is_file():
    raise SystemExit("Missing: artifacts/redis. Run scripts/fetch_redis.sh.")
datas.append((str(redis), "artifacts/redis"))

# Their licences require it (docs/licences.md).
datas += [
    (str(REPO / "packaging/NOTICE.txt"), "licences"),
    (str(REPO / "third_party/Mammo-CLIP/LICENSE.txt"), "licences/Mammo-CLIP"),
    (str(REPO / "third_party/Mammo-FM/LICENSE.txt"), "licences/Mammo-FM"),
]
datas += collect_data_files("mammofm")

hiddenimports = [
    *collect_submodules("tala"),  # Django finds its views, migrations and commands by name
    # Celery finds its parts by name.
    *collect_submodules("celery", filter=lambda name: not name.startswith("celery.contrib")),
    *collect_submodules("celery.contrib.django"),
    *collect_submodules("kombu"),
    *collect_submodules("rest_framework", filter=lambda name: ".templatetags" not in name),
    "pydicom.pixels.decoders.gdcm",  # compressed DICOMs; pydicom finds it by name
    "gdcm",
    "torch.utils.model_zoo",  # used by efficient_net_custom_utils.py, which PyInstaller does not see
]
if sys.platform == "win32":
    hiddenimports.append("tzdata")  # Windows has no time zone database
    datas += collect_data_files("tzdata")

a = Analysis(
    [str(REPO / "packaging/tala_server.py")],
    datas=datas,
    hiddenimports=hiddenimports,
    # Dependencies of the parts of Mammo-FM that we do not use.
    excludes=["transformers", "tokenizers", "huggingface_hub", "hf_xet", "safetensors", "tkinter",
              "psycopg", "psycopg_binary"],  # only for the hospital server, which is another package
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="tala-server",
    console=sys.platform != "win32",  # on Windows, a console program would open a black window
)
COLLECT(exe, a.binaries, a.datas, name="tala-server")
