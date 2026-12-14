"""Settings, read from environment variables (prefix TALA_). Defaults fit the repository layout."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]  # backend/src/tala/shared/config.py -> repository root


def _path(var: str, default: Path) -> Path:
    """An environment path; relative paths are taken from the repository root, wherever the app is started."""
    if var not in os.environ:
        return default
    path = Path(os.environ[var]).expanduser()
    return path if path.is_absolute() else REPO_ROOT / path


@dataclass(frozen=True)
class Settings:
    artifacts_dir: Path
    third_party_dir: Path
    frontend_dir: Path
    model_card: Path
    cancer_head: Path | None = None  # re-trained cancer head for a site (research/finetune/adapt_to_site.py)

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
            frontend_dir=_path("TALA_FRONTEND_DIR", REPO_ROOT / "frontend"),
            model_card=_path("TALA_MODEL_CARD", REPO_ROOT / "backend" / "config" / "models" / "mammo_clip_cancer.json"),
            cancer_head=_path("TALA_CANCER_HEAD", Path()) if "TALA_CANCER_HEAD" in os.environ else None,
        )
