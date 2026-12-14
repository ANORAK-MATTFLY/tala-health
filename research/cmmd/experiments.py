"""Does comparing left and right breasts help? Does re-training the cancer head on the new population help?

Uses the cache of extract_features.py. Patient-level 5-fold cross-validation, stratified by CMMD group: a
patient's images are never in both training and test.

  M0  current detector, as shipped (no training)
  M1  M0 + left/right comparison: logistic regression on (logit own breast, logit other breast)
  M2  cancer head re-trained on this population (logistic regression on the 2048-d embedding, per view; a breast's
      score is the mean over its views, exactly how the app scores)
  M3  M2 + left/right comparison

Evaluation sets:
  ALL   every breast. Positives: cancer breasts. Negatives: benign breasts and "no finding" breasts.
  BOTH  only patients with both breasts imaged. Positives: cancer breasts. Negatives: breasts of the benign-bilateral
        women only. The "no finding" or benign breast of a cancer patient is NOT a fair negative for a left/right
        method (its other side holds a cancer), so its specificity is reported separately and never sets thresholds.

Also: a learning curve for M2 (how many local patients does re-training need?).
Outputs: data/cmmd/experiments_report.json, artifacts/weights/heads/cmmd.pt (M2 trained on all CMMD),
         data/cmmd/bilateral_m0.json (M1 coefficients fitted on all both-sides patients).
Usage: backend/.venv/bin/python research/cmmd/experiments.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "finetune"))
from extract_features import load  # noqa: E402
from heads import bootstrap_auc, choose_c, logit, train_head  # noqa: E402

from tala.shared.config import REPO_ROOT  # noqa: E402

DATA = REPO_ROOT / "data" / "cmmd"
SEED = 7


def breast_scores(images: pd.DataFrame, col: str) -> pd.Series:
    return images.groupby(["patient", "side"])[col].mean()


def add_other_side(breasts: pd.DataFrame, col: str) -> pd.Series:
    other = breasts.set_index(["patient", "side"])[col]
    flip = {"L": "R", "R": "L"}
    return pd.Series(
        [other.get((p, flip[s]), np.nan) for p, s in zip(breasts["patient"], breasts["side"], strict=True)],
        index=breasts.index,
    )


def fit_bilateral(own: np.ndarray, other: np.ndarray, y: np.ndarray) -> LogisticRegression:
    return LogisticRegression(max_iter=1000).fit(np.c_[logit(own), logit(other)], y)


def metrics(df: pd.DataFrame, col: str, negatives_for_threshold: pd.Series) -> dict:
    y, s = df["y"].to_numpy(), df[col].to_numpy()
    thr = float(np.quantile(df.loc[negatives_for_threshold, col], 0.9))
    pos = df[df["y"] == 1][col]
    return {
        "auc": round(float(roc_auc_score(y, s)), 3),
        "ci95": bootstrap_auc(y, s, df["patient"].to_numpy()),
        "sensitivity_at_90_spec": round(float((pos > thr).mean()), 3),
        "threshold": round(thr, 4),
    }


def main() -> None:
    images = load().merge(pd.read_csv(DATA / "breasts_all.csv"), on=["patient", "side"])
    images["y"] = (images["label"] == "Malignant").astype(int)
    patients = images.groupby("patient")["group"].first().reset_index()
    print(f"{len(patients)} patients, {len(images)} images", flush=True)

    # Out-of-fold predictions for M2 (per image) and the C chosen in each fold.
    images["m2"] = np.nan
    breasts = (
        images.groupby(["patient", "side"])
        .agg(y=("y", "max"), group=("group", "first"), label=("label", "first"), m0=("p_cancer", "mean"))
        .reset_index()
    )
    breasts["m1"] = np.nan
    breasts["m3"] = np.nan
    chosen_c = []
    outer = StratifiedKFold(5, shuffle=True, random_state=SEED)
    for k, (tr, te) in enumerate(outer.split(patients, patients["group"]), 1):
        tr_p, te_p = set(patients.iloc[tr]["patient"]), set(patients.iloc[te]["patient"])
        tr_img, te_img = images[images["patient"].isin(tr_p)], images[images["patient"].isin(te_p)]
        c = choose_c(tr_img, patients.iloc[tr])
        chosen_c.append(c)
        head = train_head(tr_img, c)
        images.loc[te_img.index, "m2"] = head.predict(np.stack(te_img["embedding"]))

        # Left/right combinations, fitted on training patients with both sides imaged.
        # M3's weights are fitted on M2 scores the head did not train on (inner 3-fold), not on in-sample scores.
        tr_oof = pd.Series(index=tr_img.index, dtype=float)
        inner = patients.iloc[tr].reset_index(drop=True)
        for itr, ite in StratifiedKFold(3, shuffle=True, random_state=SEED).split(inner, inner["group"]):
            a = tr_img[tr_img["patient"].isin(inner.iloc[itr]["patient"])]
            b = tr_img[tr_img["patient"].isin(inner.iloc[ite]["patient"])]
            tr_oof[b.index] = train_head(a, c).predict(np.stack(b["embedding"]))
        tr_b = breasts[breasts["patient"].isin(tr_p)].copy()
        tr_b["m2_in"] = (
            breast_scores(tr_img.assign(m2=tr_oof), "m2")
            .reindex(pd.MultiIndex.from_frame(tr_b[["patient", "side"]]))
            .to_numpy()
        )
        for col, src in (("m1", "m0"), ("m3", "m2_in")):
            tr_b[f"{src}_other"] = add_other_side(tr_b, src)
            both = tr_b.dropna(subset=[f"{src}_other"])
            model = fit_bilateral(both[src].to_numpy(), both[f"{src}_other"].to_numpy(), both["y"].to_numpy())
            breasts.attrs.setdefault(col, []).append(model)
        print(f"  fold {k}: C={c}", flush=True)
        breasts.attrs.setdefault("folds", []).append(te_p)

    breasts["m2"] = (
        breast_scores(images, "m2").reindex(pd.MultiIndex.from_frame(breasts[["patient", "side"]])).to_numpy()
    )
    for col, src in (("m1", "m0"), ("m3", "m2")):
        other = add_other_side(breasts, src)
        for te_p, model in zip(breasts.attrs["folds"], breasts.attrs[col], strict=True):
            mask = breasts["patient"].isin(te_p) & other.notna()
            breasts.loc[mask, col] = model.predict_proba(
                np.c_[logit(breasts.loc[mask, src].to_numpy()), logit(other[mask].to_numpy())]
            )[:, 1]

    report: dict = {
        "patients": len(patients),
        "images": len(images),
        "chosen_C": chosen_c,
        "breasts": breasts.groupby(["group", "label"]).size().rename("n").reset_index().to_dict("records"),
    }
    all_neg = breasts["y"] == 0
    report["ALL"] = {m: metrics(breasts, m, all_neg) for m in ("m0", "m2")}
    # Patients with both breasts imaged (whatever their group): the only ones a left/right method can use.
    both = breasts[add_other_side(breasts, "m0").notna()].copy()
    fair = both[(both["y"] == 1) | (both["group"] == "benign_bilateral")]
    report["BOTH"] = {}
    for m in ("m0", "m1", "m2", "m3"):
        r = metrics(fair, m, fair["y"] == 0)
        contralateral = both[(both["group"] == "malignant_unilateral") & (both["y"] == 0)][m]
        r["specificity_on_no_finding_breast_of_cancer_patients"] = round(
            float((contralateral <= r["threshold"]).mean()), 3
        )
        report["BOTH"][m] = r

    # Learning curve: re-train the head on n training patients, test on held-out folds.
    curve = []
    rng = np.random.default_rng(SEED)
    c_final = float(pd.Series(chosen_c).mode()[0])
    for n in (25, 50, 100, 200, 400, None):
        oof = pd.Series(index=images.index, dtype=float)
        for tr, te in outer.split(patients, patients["group"]):
            tr_ids = patients.iloc[tr]["patient"].to_numpy()
            if n is not None and n < len(tr_ids):
                tr_ids = rng.choice(tr_ids, n, replace=False)
            tr_img = images[images["patient"].isin(set(tr_ids))]
            if tr_img["y"].nunique() < 2:
                continue
            te_img = images[images["patient"].isin(set(patients.iloc[te]["patient"]))]
            oof[te_img.index] = train_head(tr_img, c_final).predict(np.stack(te_img["embedding"]))
        b = images.assign(s=oof).dropna(subset=["s"]).groupby(["patient", "side"]).agg(s=("s", "mean"), y=("y", "max"))
        curve.append({"training_patients": n or "all (~80%)", "auc": round(float(roc_auc_score(b["y"], b["s"])), 3)})
    report["learning_curve_m2"] = curve
    report["baseline_m0_auc_all"] = report["ALL"]["m0"]["auc"]

    # Artefacts for the app: the head trained on all CMMD, and the left/right coefficients for M0.
    heads = REPO_ROOT / "artifacts" / "weights" / "heads"
    heads.mkdir(parents=True, exist_ok=True)
    torch.save(train_head(images, c_final).as_linear(), heads / "cmmd.pt")
    b = breasts.copy()
    b["m0_other"] = add_other_side(b, "m0")
    fit_on = b[b["m0_other"].notna() & ((b["y"] == 1) | (b["group"] == "benign_bilateral"))]
    bil = fit_bilateral(fit_on["m0"].to_numpy(), fit_on["m0_other"].to_numpy(), fit_on["y"].to_numpy())
    (DATA / "bilateral_m0.json").write_text(
        json.dumps(
            {"own": float(bil.coef_[0][0]), "other": float(bil.coef_[0][1]), "intercept": float(bil.intercept_[0])}
        )
    )

    (DATA / "experiments_report.json").write_text(json.dumps(report, indent=2))
    # Per-breast out-of-fold scores, for the visual report (research/cmmd/report.py).
    breasts[["patient", "side", "group", "label", "y", "m0", "m1", "m2", "m3"]].to_csv(
        DATA / "experiments_breasts.csv", index=False
    )
    print(json.dumps({k: report[k] for k in ("ALL", "BOTH", "learning_curve_m2", "chosen_C")}, indent=1))


if __name__ == "__main__":
    main()
