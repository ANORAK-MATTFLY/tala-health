"""Settings, read from environment variables (prefix TALA_). Defaults fit the repository layout."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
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


def database_path() -> Path:
    return _path("TALA_DATABASE", REPO_ROOT / "backend" / "tala.sqlite3")


def update_public_key() -> str:
    """Of the TALA team (packaging/sign_release.py). Empty until it is made: no update is then accepted."""
    file = REPO_ROOT / "backend" / "config" / "update_key.txt"
    return file.read_text(encoding="ascii").strip() if file.is_file() else ""


def updates_dir() -> Path:
    return _path("TALA_UPDATES_DIR", database_path().parent / "updates")


def redis_server_path() -> Path:
    """For the server inside the desktop app (scripts/fetch_redis.sh)."""
    return REPO_ROOT / "artifacts" / "redis" / ("redis-server.exe" if sys.platform == "win32" else "redis-server")


@dataclass(frozen=True)
class Settings:
    artifacts_dir: Path
    third_party_dir: Path
    model_card: Path
    cancer_head: Path | None = None  # re-trained cancer head for a site (research/finetune/adapt_to_site.py)
    device: str | None = None  # "cpu" to leave the GPU unused; by default the Apple GPU when there is one

    @property
    def mammo_clip_weights(self) -> Path:
        return self.artifacts_dir / "weights" / "mammo-clip-downstream" / "Models" / "Classifier" / "fine_tune"

    @property
    def mammo_clip_src(self) -> Path:
        return self.third_party_dir / "Mammo-CLIP" / "src"

    @property
    def demo_cases_dir(self) -> Path:
        return self.artifacts_dir / "demo_cases"

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            artifacts_dir=_path("TALA_ARTIFACTS_DIR", REPO_ROOT / "artifacts"),
            third_party_dir=_path("TALA_THIRD_PARTY_DIR", REPO_ROOT / "third_party"),
            model_card=_path("TALA_MODEL_CARD", REPO_ROOT / "backend" / "config" / "models" / "mammo_clip_cancer.json"),
            cancer_head=_path("TALA_CANCER_HEAD", Path()) if "TALA_CANCER_HEAD" in os.environ else None,
            device=os.environ.get("TALA_DEVICE"),
        )
