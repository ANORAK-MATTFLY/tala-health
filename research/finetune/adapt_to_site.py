"""Adapt the breast cancer detector to a hospital's own patients, and measure whether it helped.

    cd backend && uv run python ../research/finetune/adapt_to_site.py <site>

Input: data/sites/<site>/ (never committed: it holds patients' images). Either the export of TALA Central or the
de-identified DICOM files of a hospital: see site_data.py.

1. Runs the current detector once on every image (kept in data/sites/<site>/features/).
2. Compares it with a re-trained last layer on the same patients, by 5-fold cross-validation: each patient is judged by
   a layer that never saw any of their images.
3. Writes data/sites/<site>/report.json, with the decision.
4. Only when the decision is to use it: trains the layer on all patients -> artifacts/weights/heads/<site>.pt, and
   writes its model card, with its own threshold -> backend/config/models/mammo_clip_cancer_<site>.json.

A good result here is not a clinical validation: it says that the new layer ranks these patients better. It must then be
tried on other patients of the same hospital, whose diagnosis is found without it.

Licence: a layer trained on Mammo-CLIP's features inherits CC BY-NC-SA 4.0 (docs/licences.md).
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

sys.path.insert(0, str(Path(__file__).resolve().parent))
from heads import SEED, choose_c, train_head  # noqa: E402
from site_data import BadSite, add_features, read_site  # noqa: E402

from tala.breast.infrastructure.mammo_clip import MammoClipDetector  # noqa: E402
from tala.shared.config import REPO_ROOT, Settings  # noqa: E402

SPECIFICITY = 0.9
MIN_TO_MEASURE = 10  # patients with and without cancer: below, the folds cannot be made
MIN_TO_DECIDE = 30  # breasts with cancer, and patients without: below, luck decides


def cross_validate(images: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """One row per breast: patient, side, y, label, and the scores `current` and `adapted`. Also the strength of the
    regularisation to use for the final layer."""
    patients = images.groupby("patient")["y"].max().rename("strata").reset_index()
    with_cancer = int(patients["strata"].sum())
    if min(with_cancer, len(patients) - with_cancer) < MIN_TO_MEASURE:
        raise BadSite(f"{with_cancer} patients with a confirmed cancer and {len(patients) - with_cancer} without: at "
                      f"least {MIN_TO_MEASURE} of each are needed to measure anything, and {MIN_TO_DECIDE} to decide.")
    images = images.assign(adapted=np.nan)
    chosen = []
    for train, test in StratifiedKFold(5, shuffle=True, random_state=SEED).split(patients, patients["strata"]):
        seen = images[images["patient"].isin(patients.iloc[train]["patient"])]
        unseen = images[images["patient"].isin(patients.iloc[test]["patient"])]
        c = choose_c(seen, patients.iloc[train], strata="strata")
        chosen.append(c)
        images.loc[unseen.index, "adapted"] = train_head(seen, c).predict(np.stack(unseen["embedding"]))
    breasts = images.groupby(["patient", "side"], as_index=False).agg(
        y=("y", "max"), label=("label", "first"), current=("current", "mean"), adapted=("adapted", "mean"))
    return breasts, float(pd.Series(chosen).mode()[0])


def _measure(breasts: pd.DataFrame, column: str) -> dict:
    healthy, cancers = breasts.loc[breasts["y"] == 0, column], breasts.loc[breasts["y"] == 1, column]
    threshold = float(np.quantile(healthy, SPECIFICITY))
    return {"auc": float(roc_auc_score(breasts["y"], breasts[column])), "threshold": threshold,
            "sensitivity": float((cancers > threshold).mean())}


def compare(breasts: pd.DataFrame, draws: int = 1000) -> dict:
    """Both detectors on the same breasts, with the 95% margins obtained by drawing the patients again."""
    rng = np.random.default_rng(0)
    rows = list(breasts.reset_index(drop=True).groupby("patient").indices.values())
    drawn: dict[str, list[float]] = {"auc_current": [], "auc_adapted": [], "auc_gain": [], "sensitivity_gain": [],
                                     "sensitivity_adapted": []}
    for _ in range(draws):
        sample = breasts.iloc[np.concatenate([rows[i] for i in rng.integers(len(rows), size=len(rows))])]
        if sample["y"].nunique() < 2:
            continue
        current, adapted = _measure(sample, "current"), _measure(sample, "adapted")
        drawn["auc_current"].append(current["auc"])
        drawn["auc_adapted"].append(adapted["auc"])
        drawn["auc_gain"].append(adapted["auc"] - current["auc"])
        drawn["sensitivity_adapted"].append(adapted["sensitivity"])
        drawn["sensitivity_gain"].append(adapted["sensitivity"] - current["sensitivity"])
    current, adapted = _measure(breasts, "current"), _measure(breasts, "adapted")
    return {
        "current": _rounded(current),
        "adapted": _rounded(adapted),
        "auc_gain": round(adapted["auc"] - current["auc"], 3),
        "sensitivity_gain": round(adapted["sensitivity"] - current["sensitivity"], 3),
        "margins_95": {name: [round(float(np.percentile(values, q)), 3) for q in (2.5, 97.5)]
                       for name, values in drawn.items()},
    }


def _rounded(values: dict) -> dict:
    return {name: round(value, 4) for name, value in values.items()}


def decide(breasts: pd.DataFrame, result: dict) -> tuple[bool, str]:
    cancers, healthy = int(breasts["y"].sum()), breasts.loc[breasts["y"] == 0, "patient"].nunique()
    if min(cancers, healthy) < MIN_TO_DECIDE:
        return False, (f"Do not use it yet: {cancers} breasts with cancer and {healthy} patients with a breast "
                       f"without. At least {MIN_TO_DECIDE} of each are needed.")
    if result["auc_gain"] <= 0:
        return False, "Do not use it: it is not better."
    if result["margins_95"]["auc_gain"][0] <= 0:
        return False, "Do not use it yet: the gain may be luck. Collect more cases."
    if result["sensitivity_gain"] < 0:
        return False, "Do not use it: it ranks patients better, but finds fewer cancers at the alert threshold."
    return True, "Clearly better on these patients. Try it on others before it is used for care."


def write_model(site: str, images: pd.DataFrame, c: float, breasts: pd.DataFrame, result: dict, decision: str,
                root: Path = REPO_ROOT) -> tuple[Path, Path]:
    """The layer and its card. The card has the layer's fingerprint: the app refuses one without the other."""
    head = root / "artifacts" / "weights" / "heads" / f"{site}.pt"
    head.parent.mkdir(parents=True, exist_ok=True)
    torch.save(train_head(images, c).as_linear(), head)
    base = json.loads((REPO_ROOT / "backend/config/models/mammo_clip_cancer.json").read_text())
    adapted, margins = result["adapted"], result["margins_95"]
    labels = breasts["label"].value_counts()
    benign = breasts.loc[breasts["label"] == "benign", "adapted"]
    auc_by_label = {}
    for label in ("normal", "benign"):
        against = breasts[(breasts["y"] == 1) | (breasts["label"] == label)]
        # Without any breast of this kind, the figure against all the others is the closest one.
        against = against if against["y"].nunique() == 2 else breasts
        auc_by_label[label] = round(float(roc_auc_score(against["y"], against["adapted"])), 4)
    card = {
        "model": {
            **base["model"],
            "adaptation": f"last layer re-trained on {site} (L2 logistic regression, C={c})",
            "adapted_head": f"{site}.pt",
            "adapted_head_sha256": hashlib.sha256(head.read_bytes()).hexdigest(),
        },
        "evaluation": {
            "dataset": f"{site} (5-fold cross-validation by patient)",
            "unit": "breast; score = mean over its views",
            "counts": {"Malignant": int(labels.get("cancer", 0)), "Benign": int(labels.get("benign", 0)),
                       "Normal": int(labels.get("normal", 0))},
            "script": "research/finetune/adapt_to_site.py",
            "date": datetime.date.today().isoformat(),
            "comparison": result,
            "decision": decision,
        },
        "performance": {
            "auc_cancer_vs_normal": auc_by_label["normal"],
            "auc_cancer_vs_benign": auc_by_label["benign"],
            "auc_cancer_vs_rest": adapted["auc"],
            "auc_cancer_vs_rest_ci95": margins["auc_adapted"],
        },
        "operating_point": {
            "rule": f"{int(SPECIFICITY * 100)}% specificity on the site's breasts without cancer",
            "threshold": adapted["threshold"],
            "specificity": SPECIFICITY,
            "sensitivity": adapted["sensitivity"],
            "sensitivity_ci95": margins["sensitivity_adapted"],
            "benign_flagged": round(float((benign > adapted["threshold"]).mean()), 4) if len(benign) else 0.0,
        },
        # No calibration ("85 breasts in 100..."): it would need far more cases. The app then leaves that sentence out.
    }
    path = root / "backend" / "config" / "models" / f"mammo_clip_cancer_{site}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(card, indent=2) + "\n")
    return head, path


def main(site: str) -> None:
    if not re.fullmatch(r"[a-z0-9_-]+", site):
        raise BadSite("The name of the site must have only small letters, digits, - and _.")
    folder = REPO_ROOT / "data" / "sites" / site
    images = read_site(folder)
    print(f"{site}: {images['patient'].nunique()} patients, {len(images)} images, "
          f"{len(images[images['y'] == 1].groupby(['patient', 'side']))} breasts with cancer", flush=True)
    settings = Settings.from_env()
    # Without the layer of another site: `current` is what every hospital has.
    detector = MammoClipDetector(settings.mammo_clip_weights, settings.mammo_clip_src, device=settings.device)
    images = add_features(images, folder / "features", detector)
    breasts, c = cross_validate(images)
    result = compare(breasts)
    use, decision = decide(breasts, result)
    report = {"date": datetime.date.today().isoformat(), "patients": int(breasts["patient"].nunique()),
              "breasts": {k: int(v) for k, v in breasts["label"].value_counts().items()}, **result, "use": use,
              "decision": decision}
    (folder / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    if not use:
        print("No model was written.")
        return
    head, card = write_model(site, images, c, breasts, result, decision)
    print(f"To try it:\n  TALA_CANCER_HEAD={head} TALA_MODEL_CARD={card} make run")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        main(sys.argv[1])
    except BadSite as exc:
        sys.exit(str(exc))
