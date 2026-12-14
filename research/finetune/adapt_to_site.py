"""Adapt the breast cancer detector to a hospital's own patients, and measure whether it helped.

Input: a site folder (never committed; it holds patient images):
  data/sites/<site>/labels.csv          patient,side,label   (label: cancer | benign | normal, per breast,
                                         from biopsy or follow-up; side: L or R)
  data/sites/<site>/dicom/<patient>/*.dcm  the exam's DICOM files, de-identified

Steps:
  1. Run the current detector once on every image (cached in data/sites/<site>/features/).
  2. Patient-level 5-fold cross-validation: current detector vs re-trained cancer head, same patients.
  3. Re-train the head on all patients -> artifacts/weights/heads/<site>.pt
  4. Write a model card -> backend/config/models/mammo_clip_cancer_<site>.json, with the threshold set at 90%
     specificity on the site's out-of-fold scores and the cross-validated performance.

Then run the app with it:
  TALA_CANCER_HEAD=artifacts/weights/heads/<site>.pt \\
  TALA_MODEL_CARD=backend/config/models/mammo_clip_cancer_<site>.json make run

Only deploy the head if step 2 shows a clear gain (the report says so). Licence: a head derived from Mammo-CLIP
weights inherits CC BY-NC-SA 4.0.

Usage: backend/.venv/bin/python research/finetune/adapt_to_site.py <site>
"""

from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.model_selection import StratifiedKFold

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cmmd"))
from extract_features import extract, load  # noqa: E402
from heads import SEED, bootstrap_auc, choose_c, train_head  # noqa: E402

from tala.shared.config import REPO_ROOT  # noqa: E402

LABELS = {"cancer": 1, "malignant": 1, "benign": 0, "normal": 0}
SPECIFICITY = 0.9
MIN_CANCERS = 30  # below this, cross-validated numbers are too noisy to decide anything


def evaluate(breasts: pd.DataFrame, col: str) -> dict:
    y, s = breasts["y"].to_numpy(), breasts[col].to_numpy()
    from sklearn.metrics import roc_auc_score

    thr = float(np.quantile(breasts.loc[breasts["y"] == 0, col], SPECIFICITY))
    return {
        "auc": round(float(roc_auc_score(y, s)), 3),
        "ci95": bootstrap_auc(y, s, breasts["patient"].to_numpy()),
        "threshold": round(thr, 4),
        "sensitivity": round(float((breasts.loc[breasts["y"] == 1, col] > thr).mean()), 3),
        "benign_flagged": round(float((breasts.loc[breasts["label"] == "benign", col] > thr).mean()), 3)
        if (breasts["label"] == "benign").any()
        else None,
    }


def main(site: str) -> None:
    root = REPO_ROOT / "data" / "sites" / site
    labels = pd.read_csv(root / "labels.csv", dtype=str)
    labels["label"] = labels["label"].str.strip().str.lower()
    unknown = set(labels["label"]) - set(LABELS)
    if unknown:
        sys.exit(f"Unknown labels in labels.csv: {sorted(unknown)} (use cancer, benign or normal)")
    labels["y"] = labels["label"].map(LABELS)
    n_cancer = int(labels["y"].sum())
    print(f"{site}: {labels['patient'].nunique()} patients, {len(labels)} breasts, {n_cancer} with cancer", flush=True)
    if n_cancer < MIN_CANCERS:
        print(f"WARNING: only {n_cancer} cancers; results will be very uncertain (aim for {MIN_CANCERS}+).")

    extract(root / "dicom", sorted(labels["patient"].unique()), root / "features")
    images = load(root / "features").merge(labels, on=["patient", "side"])
    patients = images.groupby("patient")["y"].max().rename("strata").reset_index()

    images["adapted"] = np.nan
    chosen = []
    for tr, te in StratifiedKFold(5, shuffle=True, random_state=SEED).split(patients, patients["strata"]):
        tr_img = images[images["patient"].isin(patients.iloc[tr]["patient"])]
        te_img = images[images["patient"].isin(patients.iloc[te]["patient"])]
        c = choose_c(tr_img, patients.iloc[tr], strata="strata")
        chosen.append(c)
        images.loc[te_img.index, "adapted"] = train_head(tr_img, c).predict(np.stack(te_img["embedding"]))
    breasts = (
        images.groupby(["patient", "side"])
        .agg(y=("y", "max"), label=("label", "first"), current=("p_cancer", "mean"), adapted=("adapted", "mean"))
        .reset_index()
    )
    result = {"current": evaluate(breasts, "current"), "adapted": evaluate(breasts, "adapted")}
    gain = result["adapted"]["auc"] - result["current"]["auc"]
    clear = result["adapted"]["ci95"][0] > result["current"]["auc"]
    verdict = (
        "Deploy: the adapted head is clearly better."
        if clear
        else "Do not deploy yet: the gain is within the uncertainty. Collect more cases."
        if gain > 0
        else "Do not deploy: the adapted head is not better."
    )
    print(json.dumps(result, indent=1), f"\nAUC gain {gain:+.3f}. {verdict}")

    c_final = float(pd.Series(chosen).mode()[0])
    head_path = REPO_ROOT / "artifacts" / "weights" / "heads" / f"{site}.pt"
    head_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(train_head(images, c_final).as_linear(), head_path)

    base_card = json.loads((REPO_ROOT / "backend/config/models/mammo_clip_cancer.json").read_text())
    counts = {
        "Malignant": int((breasts["y"] == 1).sum()),
        "Benign": int((breasts["label"] == "benign").sum()),
        "Normal": int((breasts["label"] == "normal").sum()),
    }
    a = result["adapted"]
    card = {
        "model": {
            **base_card["model"],
            "adapted_head": str(head_path.relative_to(REPO_ROOT)),
            "adaptation": f"cancer head re-trained on {site} (L2 logistic regression, C={c_final})",
        },
        "evaluation": {
            "dataset": f"{site} (patient-level 5-fold cross-validation)",
            "unit": "breast; score = mean over its views",
            "counts": counts,
            "script": "research/finetune/adapt_to_site.py",
            "date": datetime.date.today().isoformat(),
            "current_detector_on_this_site": result["current"],
            "verdict": verdict,
        },
        "performance": {
            "auc_cancer_vs_normal": a["auc"],
            "auc_cancer_vs_normal_ci95": a["ci95"],
            "auc_cancer_vs_benign": a["auc"],
            "note": "AUC against all non-cancer breasts of the site",
        },
        "operating_point": {
            "rule": f"{int(SPECIFICITY * 100)}% specificity on the site's non-cancer breasts",
            "threshold": a["threshold"],
            "specificity": SPECIFICITY,
            "sensitivity": a["sensitivity"],
            "benign_flagged": a["benign_flagged"] or 0.0,
        },
    }
    card_path = REPO_ROOT / "backend" / "config" / "models" / f"mammo_clip_cancer_{site}.json"
    card_path.write_text(json.dumps(card, indent=2) + "\n")
    print(f"Head: {head_path}\nModel card: {card_path}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
