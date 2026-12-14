"""Run the detector once on every image of data/cmmd/breasts_all.csv and cache what experiments need.

Per image: cancer / mass / calcification probabilities and the 2048-d embedding the cancer head reads.
Cached per patient in data/cmmd/features/<PatientID>.npz, so the script can be stopped and resumed.

Usage: backend/.venv/bin/python research/cmmd/extract_features.py
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd
import pydicom

from tala.breast.infrastructure.decoders import MammoFmDecoder
from tala.breast.infrastructure.mammo_clip import MammoClipDetector
from tala.shared.config import REPO_ROOT, Settings

DATA = REPO_ROOT / "data" / "cmmd"


def main() -> None:
    extract(DATA / "dicom", sorted(pd.read_csv(DATA / "breasts_all.csv")["patient"].unique()), DATA / "features")


def extract(dicom_root: Path, patients: list[str], out: Path) -> None:
    """Score every DICOM in dicom_root/<patient>/ once; cache per patient in out/<patient>.npz (resumable)."""
    settings = Settings.from_env()
    decoder, detector = MammoFmDecoder(), MammoClipDetector(settings.mammo_clip_weights, settings.mammo_clip_src)
    out.mkdir(parents=True, exist_ok=True)
    started, done = time.time(), 0
    for i, pid in enumerate(patients, 1):
        target = out / f"{pid}.npz"
        if target.exists():
            continue
        sides, files, probs, embeddings = [], [], [], []
        for path in sorted((dicom_root / pid).glob("*.dcm")):
            findings, emb = detector.assess_with_embedding(decoder.decode(path.name, path.read_bytes()))
            sides.append(str(pydicom.dcmread(path, stop_before_pixels=True).get("ImageLaterality")))
            files.append(path.name)
            probs.append([findings.cancer.value, findings.mass.value, findings.calcification.value])
            embeddings.append(emb.astype(np.float32))
        np.savez(
            target, sides=np.array(sides), files=np.array(files), probs=np.array(probs), embeddings=np.stack(embeddings)
        )
        done += 1
        if done % 25 == 0:
            rate = (time.time() - started) / done
            print(
                f"  {i}/{len(patients)} patients, {rate:.1f}s each, ~{rate * (len(patients) - i) / 60:.0f} min left",
                flush=True,
            )
    print("done")


def load(features_dir: Path = DATA / "features") -> pd.DataFrame:
    """One row per image: patient, side, file, p_cancer, p_mass, p_calc, embedding (np.ndarray)."""
    rows = []
    for f in sorted(features_dir.glob("*.npz")):
        z = np.load(f)
        for side, file, p, emb in zip(z["sides"], z["files"], z["probs"], z["embeddings"], strict=True):
            rows.append(
                {
                    "patient": f.stem,
                    "side": str(side),
                    "file": str(file),
                    "p_cancer": p[0],
                    "p_mass": p[1],
                    "p_calc": p[2],
                    "embedding": emb,
                }
            )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    main()
