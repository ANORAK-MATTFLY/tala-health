"""Settings, read from environment variables (prefix TALA_). Defaults fit the repository layout."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, replace
from pathlib import Path

# The installed app (packaging/tala_server.spec) carries the files it needs in the same layout as the repository.
_FROZEN = getattr(sys, "frozen", False)
REPO_ROOT = Path(sys._MEIPASS) if _FROZEN else Path(__file__).resolve().parents[4]


def _path(var: str, default: Path) -> Path:
    """An environment path; relative paths are taken from the repository root, wherever the app is started."""
    if var not in os.environ:
        return default
    path = Path(os.environ[var]).expanduser()
    return path if path.is_absolute() else REPO_ROOT / path


def version() -> str:
    """Of the installers: written in the package by packaging/version.py."""
    file = REPO_ROOT / "VERSION"
    return file.read_text(encoding="ascii").strip() if _FROZEN and file.is_file() else "0.0.0"


def update_public_key() -> str:
    """Of the TALA team (packaging/sign_release.py). Empty until it is made: no update is then accepted."""
    file = REPO_ROOT / "backend" / "config" / "update_key.txt"
    return file.read_text(encoding="ascii").strip() if file.is_file() else ""


def redis_server_path() -> Path:
    """For the server inside the desktop app (scripts/fetch_redis.sh)."""
    return REPO_ROOT / "artifacts" / "redis" / ("redis-server.exe" if sys.platform == "win32" else "redis-server")


def postgres_bin() -> Path | None:
    """Where PostgreSQL's programs are, when they are not where we look for them."""
    folder = os.environ.get("TALA_POSTGRES_BIN")
    return Path(folder) if folder else None


def _model_dir() -> Path | None:
    return _path("TALA_MODEL_DIR", Path()) if os.environ.get("TALA_MODEL_DIR") else None


def _sybil_dir() -> Path | None:
    return _path("TALA_SYBIL_DIR", Path()) if os.environ.get("TALA_SYBIL_DIR") else None


@dataclass(frozen=True)
class ServerConfig:
    """What kind of server this process is. Each field is an environment variable: `debug` is TALA_DEBUG.

    `make run` takes them from the shell. The installed programs choose them with `export` before Django starts; their
    worker, another process, then finds the same ones. Django reads them in tala.api.settings, and the rest of the code
    asks Django.
    """

    database: Path  # of a computer; the hospital server has PostgreSQL
    updates_dir: Path  # where the installers of a new version wait
    update_public_key: str  # who may sign them
    licence_public_key: str
    secret_key: str
    debug: bool
    allowed_hosts: tuple[str, ...]
    time_zone: str
    standalone: bool  # inside the desktop app
    redis_url: str | None
    hospital_server: str | None  # its address, on a computer connected to one
    hospital_server_code: str
    is_hospital_server: bool
    postgres_port: int | None
    postgres_password: str
    model_dir: Path | None  # the model chosen for this start (tala.updates.installed_model); None for `make run`
    sybil_dir: Path | None  # the chest CT model, in the data folder too (tala.chest.infrastructure.weights)
    exams_key: Path | None  # of the history (tala.exams); by default next to the database

    @classmethod
    def from_env(cls) -> ServerConfig:
        env = os.environ.get
        database = _path("TALA_DATABASE", REPO_ROOT / "backend" / "tala.sqlite3")
        postgres_port = env("TALA_POSTGRES_PORT")
        return cls(
            database=database,
            updates_dir=_path("TALA_UPDATES_DIR", database.parent / "updates"),
            update_public_key=env("TALA_UPDATE_PUBLIC_KEY") or update_public_key(),
            licence_public_key=env("TALA_LICENCE_PUBLIC_KEY", ""),
            secret_key=env("TALA_SECRET_KEY", ""),
            debug=env("TALA_DEBUG") == "1",
            allowed_hosts=tuple(filter(None, env("TALA_ALLOWED_HOSTS", "").split(","))),
            time_zone=env("TALA_TIME_ZONE", "Africa/Kinshasa"),
            standalone=env("TALA_STANDALONE") == "1",
            redis_url=env("TALA_REDIS_URL") or None,
            hospital_server=env("TALA_HOSPITAL_SERVER") or None,
            hospital_server_code=env("TALA_HOSPITAL_SERVER_CODE", ""),
            is_hospital_server=env("TALA_IS_HOSPITAL_SERVER") == "1",
            postgres_port=int(postgres_port) if postgres_port else None,
            postgres_password=env("TALA_POSTGRES_PASSWORD", ""),
            model_dir=_model_dir(),
            sybil_dir=_sybil_dir(),
            exams_key=_path("TALA_EXAMS_KEY", Path()) if env("TALA_EXAMS_KEY") else None,
        )


def export(**changes: object) -> None:
    """Changes these fields of ServerConfig, for this process and those it starts. Before Django starts: it reads them
    only once."""
    replace(ServerConfig.from_env(), **changes)  # refuses a name that does not exist
    for name, value in changes.items():
        if isinstance(value, tuple):
            value = ",".join(value)
        os.environ[f"TALA_{name.upper()}"] = "1" if value is True else str(value or "")
    os.environ["DJANGO_SETTINGS_MODULE"] = "tala.api.settings"


@dataclass(frozen=True)
class Settings:
    """Where the model and its files are: in a package (packaging/build_model.py) when `model_dir` is set, as in the
    installed app, otherwise in the repository."""

    artifacts_dir: Path
    third_party_dir: Path
    model_card: Path
    cancer_head: Path | None = None  # re-trained cancer head for a site (research/finetune/adapt_to_site.py)
    model_dir: Path | None = None
    sybil_dir: Path | None = None
    device: str | None = None  # "cpu" to leave the GPU unused; by default the Apple GPU when there is one

    @property
    def mammo_clip_weights(self) -> Path:
        if self.model_dir:
            return self.model_dir / "weights"
        return self.artifacts_dir / "weights" / "mammo-clip-downstream" / "Models" / "Classifier" / "fine_tune"

    @property
    def mammo_clip_src(self) -> Path:
        return self.third_party_dir / "Mammo-CLIP" / "src"

    @property
    def sybil_weights(self) -> Path:
        return self.sybil_dir or self.artifacts_dir / "weights" / "sybil"

    @property
    def demo_cases_dir(self) -> Path:
        return self.artifacts_dir / "demo_cases"

    @classmethod
    def from_env(cls) -> Settings:
        model_dir = _model_dir()
        card = REPO_ROOT / "backend" / "config" / "models" / "mammo_clip_cancer.json"
        head = _path("TALA_CANCER_HEAD", Path()) if "TALA_CANCER_HEAD" in os.environ else None
        if model_dir:
            card = model_dir / "card.json"
            head = model_dir / "head.pt" if (model_dir / "head.pt").is_file() else None
        return cls(
            artifacts_dir=_path("TALA_ARTIFACTS_DIR", REPO_ROOT / "artifacts"),
            third_party_dir=_path("TALA_THIRD_PARTY_DIR", REPO_ROOT / "third_party"),
            model_card=card if model_dir else _path("TALA_MODEL_CARD", card),
            cancer_head=head,
            model_dir=model_dir,
            sybil_dir=_sybil_dir(),
            device=os.environ.get("TALA_DEVICE"),
        )
