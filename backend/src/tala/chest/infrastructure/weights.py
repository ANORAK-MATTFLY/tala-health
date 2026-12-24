"""Sybil's files (scripts/fetch_sybil_weights.sh). Apart from sybil.py, which loads PyTorch."""
import logging
import shutil
from pathlib import Path

NETWORKS = 5
CALIBRATION = "sybil_ensemble_simple_calibrator.json"
log = logging.getLogger("tala")


def is_installed(folder: Path) -> bool:
    return (folder / CALIBRATION).is_file() and len(list(folder.glob("*.ckpt"))) == NETWORKS


def _contents(folder: Path) -> dict[str, int]:
    return {file.name: file.stat().st_size for file in folder.glob("*")}  # empty when there is no folder


def keep(in_the_app: Path, folder: Path) -> Path:
    """Where to read them. The full installer brings them inside the app; they are copied to the data folder, because
    the installer without the models replaces the app. Those of a newer full installer replace the ones kept."""
    if not is_installed(in_the_app) or _contents(in_the_app) == _contents(folder):
        return folder
    partial = folder.with_name(f"{folder.name}.partial")
    try:
        shutil.rmtree(partial, ignore_errors=True)
        shutil.copytree(in_the_app, partial)
        shutil.rmtree(folder, ignore_errors=True)
        partial.rename(folder)
    except OSError as exc:  # a full disk, for example: mammograms must work all the same
        log.error("Sybil's files could not be copied to the data folder: %s", exc)
        shutil.rmtree(partial, ignore_errors=True)
        return in_the_app
    return folder
