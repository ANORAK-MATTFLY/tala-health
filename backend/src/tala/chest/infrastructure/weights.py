"""Whether Sybil's files are here (scripts/fetch_sybil_weights.sh). Apart from sybil.py, which loads PyTorch."""
from pathlib import Path

NETWORKS = 5
CALIBRATION = "sybil_ensemble_simple_calibrator.json"


def is_installed(folder: Path) -> bool:
    return (folder / CALIBRATION).is_file() and len(list(folder.glob("*.ckpt"))) == NETWORKS
