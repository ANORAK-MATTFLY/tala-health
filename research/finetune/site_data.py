"""The images and diagnoses of a site, ready for training, from one of two kinds of folder in data/sites/<site>/.

A. Exported by TALA Central (`pnpm export-images`): labels.csv, with one line per image, and the images next to it.
B. Given by a hospital, de-identified: labels.csv with patient,side,label (cancer | benign | normal, from biopsy or
   follow-up), and dicom/<patient>/*.dcm.

Wrong diagnoses teach the model wrong things. From TALA Central, only these are used:
  cancer   "cancer", confirmed by a biopsy
  benign   "no cancer", confirmed by a biopsy
  normal   "no cancer", according to a radiologist: without a suspicion, there is no biopsy
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pydicom
from PIL import Image

from tala.breast.domain.model import Mammogram, SourceFormat
from tala.breast.infrastructure.decoders import INPUT_SIZE, MammoFmDecoder

LABELS = {"cancer": "cancer", "malignant": "cancer", "benign": "benign", "normal": "normal"}
CONFIRMED = {("cancer", "biopsy"): "cancer", ("no_cancer", "biopsy"): "benign", ("no_cancer", "radiologist"): "normal"}


class BadSite(Exception):
    """The folder cannot be used as it is."""


def read_site(root: Path) -> pd.DataFrame:
    """One row per image: patient, side, label, y (1 for cancer), path. Side and label are per breast."""
    labels = pd.read_csv(root / "labels.csv", dtype=str, keep_default_na=False)
    images = _from_central(root, labels) if "basis" in labels else _from_hospital(root, labels)
    if images.empty:
        raise BadSite("No image has a confirmed diagnosis.")
    both = images.groupby(["patient", "side"])["label"].nunique()
    if (both > 1).any():
        raise BadSite(f"Two diagnoses for the same breast: {both[both > 1].index.tolist()[:5]}")
    images["y"] = (images["label"] == "cancer").astype(int)
    images["sha256"] = [hashlib.sha256(path.read_bytes()).hexdigest() for path in images["path"]]
    # In training under one name and in the test under another, an image would make the model look better than it is.
    owners = images.groupby("sha256")["patient"].nunique()
    if (owners > 1).any():
        files = images.loc[images["sha256"].isin(owners[owners > 1].index), "path"]
        raise BadSite(f"The same image is given for several patients: {[str(f) for f in files[:4]]}")
    return images.drop_duplicates("sha256").reset_index(drop=True)


def _from_central(root: Path, labels: pd.DataFrame) -> pd.DataFrame:
    labels["label"] = [CONFIRMED.get(key) for key in zip(labels["conclusion"], labels["basis"], strict=True)]
    used = labels.dropna(subset=["label"])
    print(f"{len(labels) - len(used)} of {len(labels)} images left out: no confirmed diagnosis", flush=True)
    # TALA Central knows exams, not patients: a woman who came twice counts as two.
    return pd.DataFrame({"patient": used["exam"], "side": used["side"], "label": used["label"],
                         "path": [root / file for file in used["file"]]})


def _from_hospital(root: Path, labels: pd.DataFrame) -> pd.DataFrame:
    given = labels["label"].str.strip().str.lower()
    unknown = set(given) - set(LABELS)
    if unknown:
        raise BadSite(f"Unknown labels in labels.csv: {sorted(unknown)} (use cancer, benign or normal)")
    labels["label"] = given.map(LABELS)
    files = []
    for patient in sorted(labels["patient"].unique()):
        found = sorted((root / "dicom" / patient).glob("*.dcm"))
        if not found:
            raise BadSite(f"No image for patient {patient} in {root / 'dicom' / patient}")
        files += [(patient, path, _side(path)) for path in found]
    images = pd.DataFrame(files, columns=["patient", "path", "side"])
    unnamed = images.loc[images["side"].isna(), "path"]
    if len(unnamed):
        raise BadSite(f"{len(unnamed)} files do not say which breast they show, such as {unnamed.iloc[0]}")
    return images.merge(labels[["patient", "side", "label"]], on=["patient", "side"])


def _side(path: Path) -> str | None:
    side = str(pydicom.dcmread(path, stop_before_pixels=True, force=True).get("ImageLaterality", "") or "").upper()
    return side if side in ("L", "R") else None


def open_image(path: Path) -> Mammogram:
    """As the app prepares it. Those of TALA Central already are: cropping them again would change them."""
    if path.suffix.lower() != ".png":
        return MammoFmDecoder().decode(path.name, path.read_bytes())
    with Image.open(path) as picture:
        if picture.mode != "L" or picture.size != INPUT_SIZE:
            raise BadSite(f"{path} does not come from TALA Central: {picture.mode}, {picture.size}")
        return Mammogram(path.name, np.asarray(picture), SourceFormat.DICOM)


def add_features(images: pd.DataFrame, cache: Path, detector) -> pd.DataFrame:
    """Adds what the detector says of each image, `current`, and the `embedding` its last layer reads. Takes about a
    second per image the first time. Kept by content: an image that changed is analysed again."""
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    scores, embeddings = [], []
    for done, row in enumerate(images.itertuples(), 1):
        kept = cache / f"{row.sha256}.npz"
        if not kept.exists():
            findings, embedding = detector.assess_with_embedding(open_image(row.path))
            partial = kept.with_suffix(".partial.npz")
            np.savez(partial, score=findings.cancer.value, embedding=embedding.astype(np.float32))
            partial.replace(kept)
            if done % 50 == 0:
                print(f"  {done}/{len(images)} images", flush=True)
        with np.load(kept) as values:
            scores.append(float(values["score"]))
            embeddings.append(values["embedding"])
    return images.assign(current=scores, embedding=embeddings)
