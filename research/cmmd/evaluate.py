"""Measure the breast cancer detector on all of CMMD and write the model card the app reads.

Uses the backend's own adapters (decoder + detector), so the numbers describe exactly what the app runs.
A breast's score is the mean over its views, as in the app's AlertPolicy. The threshold is set at 90% specificity
on breasts with no reported finding.

Run from the repository root:  make evaluate
Inputs:  data/cmmd/breasts_all.csv (fetch_extended.py: all of CMMD) and the per-image scores cached by
         extract_features.py in data/cmmd/features/
Outputs: data/cmmd/scores_breasts.csv,
         data/cmmd/eval_report.json, backend/config/models/mammo_clip_cancer.json (model card)
"""
from __future__ import annotations

import datetime
import json

import numpy as np
import pandas as pd
from extract_features import load
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import roc_auc_score

from tala.shared.config import REPO_ROOT, Settings

DATA = REPO_ROOT / "data" / "cmmd"
SPECIFICITY = 0.9


def score_images() -> pd.DataFrame:
    """Per-image cancer probability from the feature cache (extract_features.py runs the backend's detector)."""
    images = load(DATA / "features")
    if images.empty:
        raise SystemExit("No scores yet: run research/cmmd/extract_features.py first.")
    return images.rename(columns={"p_cancer": "p"})[["patient", "side", "file", "p"]]


def bootstrap_auc(y: np.ndarray, s: np.ndarray, groups: np.ndarray, n: int = 1000, seed: int = 0) -> list[float]:
    """95% CI, resampling patients (a patient can contribute two breasts)."""
    rng = np.random.default_rng(seed)
    idx_by_group = {g: np.where(groups == g)[0] for g in np.unique(groups)}
    keys = list(idx_by_group)
    aucs = []
    for _ in range(n):
        idx = np.concatenate([idx_by_group[g] for g in rng.choice(keys, len(keys))])
        if len(np.unique(y[idx])) == 2:
            aucs.append(roc_auc_score(y[idx], s[idx]))
    return [float(np.percentile(aucs, 2.5)), float(np.percentile(aucs, 97.5))]


def auc(df: pd.DataFrame, negatives: list[str]) -> tuple[float, list[float]]:
    sub = df[df["label"].isin(["Malignant", *negatives])]
    y, s = (sub["label"] == "Malignant").to_numpy().astype(int), sub["p"].to_numpy()
    return float(roc_auc_score(y, s)), bootstrap_auc(y, s, sub["patient"].to_numpy())


def study_calibration(scores: np.ndarray, is_cancer: np.ndarray) -> dict:
    """Score -> share of breasts with that score that had cancer IN THIS STUDY (isotonic regression: the share can
    only rise with the score). It depends on how common cancer was in the study, recorded as `prevalence`; the app
    shows it next to the percentage, because a screening population has far fewer cancers."""
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(scores, is_cancer.astype(float))
    xs, ys = iso.X_thresholds_, iso.y_thresholds_
    keep = np.r_[True, np.diff(ys) != 0] | np.r_[np.diff(ys) != 0, True]  # step corners only
    return {
        "method": "isotonic regression on breast scores",
        "meaning": "share of breasts with this score that had cancer in the evaluation study",
        "prevalence": round(float(is_cancer.mean()), 4),
        "points": [[round(float(x), 4), round(float(y), 4)] for x, y in zip(xs[keep], ys[keep], strict=True)],
    }


def main() -> None:
    settings = Settings.from_env()
    images = score_images()
    breasts = pd.read_csv(DATA / "breasts_all.csv").merge(
        images.groupby(["patient", "side"])["p"].mean().reset_index(), on=["patient", "side"])
    breasts.to_csv(DATA / "scores_breasts.csv", index=False)

    groups = {k: breasts[breasts["label"] == k]["p"] for k in ("Malignant", "Benign", "Normal")}
    threshold = float(np.quantile(groups["Normal"], SPECIFICITY))
    auc_normal, ci_normal = auc(breasts, ["Normal"])
    auc_benign, ci_benign = auc(breasts, ["Benign"])
    report = {
        "n_breasts": {k: int(len(v)) for k, v in groups.items()},
        "auc_cancer_vs_normal": [auc_normal, ci_normal],
        "auc_cancer_vs_benign": [auc_benign, ci_benign],
        "auc_cancer_vs_rest": auc(breasts, ["Normal", "Benign"]),
        "median_score": {k: float(v.median()) for k, v in groups.items()},
        "operating_points": {
            f"spec{int(spec * 100)}": {
                "threshold": float(np.quantile(groups["Normal"], spec)),
                "sensitivity": float((groups["Malignant"] > np.quantile(groups["Normal"], spec)).mean()),
                "benign_flagged": float((groups["Benign"] > np.quantile(groups["Normal"], spec)).mean()),
            } for spec in (0.9, 0.8)
        },
    }
    (DATA / "eval_report.json").write_text(json.dumps(report, indent=2))

    calibration = study_calibration(breasts["p"].to_numpy(), (breasts["label"] == "Malignant").to_numpy())
    # Same, for a single view (an image's score; the label is its breast's diagnosis).
    views = images.merge(breasts[["patient", "side", "label"]], on=["patient", "side"])
    view_calibration = study_calibration(views["p"].to_numpy(), (views["label"] == "Malignant").to_numpy())

    # How often one view of a cancer passes the threshold and the other does not: why one view is not enough.
    cancers = views[views["label"] == "Malignant"].groupby(["patient", "side"])["p"].agg(["min", "max", "size"])
    cancers = cancers[cancers["size"] == 2]
    views_disagree = float(((cancers["min"] <= threshold) & (cancers["max"] > threshold)).mean())

    card_path = settings.model_card
    card = json.loads(card_path.read_text()) if card_path.exists() else {}
    card.update({
        "evaluation": {
            "dataset": "CMMD (Chinese Mammography Database, TCIA, CC BY 4.0)",
            "unit": "breast; score = mean over its views",
            "counts": report["n_breasts"],
            "script": "research/cmmd/evaluate.py",
            "date": datetime.date.today().isoformat(),
        },
        "performance": {
            "auc_cancer_vs_normal": round(auc_normal, 4), "auc_cancer_vs_normal_ci95": [round(x, 4) for x in ci_normal],
            "auc_cancer_vs_benign": round(auc_benign, 4), "auc_cancer_vs_benign_ci95": [round(x, 4) for x in ci_benign],
        },
        "operating_point": {
            "rule": f"{int(SPECIFICITY * 100)}% specificity on breasts with no reported finding",
            "threshold": round(threshold, 4),
            "specificity": SPECIFICITY,
            "sensitivity": round(report["operating_points"]["spec90"]["sensitivity"], 4),
            "benign_flagged": round(report["operating_points"]["spec90"]["benign_flagged"], 4),
            "views_disagree_on_cancers": round(views_disagree, 4),
        },
        "calibration": calibration,
        "view_calibration": view_calibration,
    })
    card_path.write_text(json.dumps(card, indent=2) + "\n")
    print(json.dumps({k: card[k] for k in ("performance", "operating_point")}, indent=2))


if __name__ == "__main__":
    main()
