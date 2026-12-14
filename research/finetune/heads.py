"""Re-training the detector's cancer head on a new population: shared by the CMMD experiments and site adaptation.

Why only the head: the encoder (30 M parameters) stays as trained on tens of thousands of mammograms. With the few
hundred local cases a hospital can provide, re-fitting the final linear layer (2048 weights) on the encoder's
features is what is statistically safe. It keeps the same shape as the original layer, so the app loads it in place
and the heatmap keeps working.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold

C_GRID = (0.001, 0.003, 0.01, 0.03, 0.1)
SEED = 7


def logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


class Head:
    """Standardise embeddings, then L2 logistic regression. Exports as a plain linear layer for the app."""

    def __init__(self, c: float):
        self.c = c

    def fit(self, x: np.ndarray, y: np.ndarray) -> Head:
        self.mu, self.sd = x.mean(0), x.std(0) + 1e-6
        self.lr = LogisticRegression(C=self.c, max_iter=3000, class_weight="balanced").fit((x - self.mu) / self.sd, y)
        return self

    def predict(self, x: np.ndarray) -> np.ndarray:
        return self.lr.predict_proba((x - self.mu) / self.sd)[:, 1]

    def as_linear(self) -> dict[str, torch.Tensor]:
        """The same function as a Linear(2048, 1) on raw embeddings: the shape of the original cancer head."""
        w = self.lr.coef_[0] / self.sd
        b = self.lr.intercept_[0] - float((self.lr.coef_[0] * self.mu / self.sd).sum())
        return {"weight": torch.tensor(w, dtype=torch.float32), "bias": torch.tensor([b], dtype=torch.float32)}


def train_head(images: pd.DataFrame, c: float) -> Head:
    """images: one row per view with columns `embedding` and `y` (the breast's label)."""
    return Head(c).fit(np.stack(images["embedding"]), images["y"].to_numpy())


def breast_auc(images: pd.DataFrame, col: str) -> float:
    b = images.groupby(["patient", "side"]).agg(s=(col, "mean"), y=("y", "max"))
    return float(roc_auc_score(b["y"], b["s"]))


def choose_c(images: pd.DataFrame, patients: pd.DataFrame, strata: str = "group") -> float:
    """Inner 3-fold CV over patients: the regularisation with the best breast-level AUC."""
    best, best_auc = C_GRID[0], -1.0
    folds = StratifiedKFold(3, shuffle=True, random_state=SEED)
    for c in C_GRID:
        oof = pd.Series(index=images.index, dtype=float)
        for tr, te in folds.split(patients, patients[strata]):
            tr_img = images[images["patient"].isin(patients.iloc[tr]["patient"])]
            te_img = images[images["patient"].isin(patients.iloc[te]["patient"])]
            oof[te_img.index] = train_head(tr_img, c).predict(np.stack(te_img["embedding"]))
        auc = breast_auc(images.assign(s=oof), "s")
        if auc > best_auc:
            best, best_auc = c, auc
    return best


def bootstrap_auc(y: np.ndarray, s: np.ndarray, groups: np.ndarray, n: int = 1000) -> list[float]:
    """95% CI, resampling patients."""
    rng = np.random.default_rng(0)
    idx = {g: np.where(groups == g)[0] for g in np.unique(groups)}
    keys = list(idx)
    out = []
    for _ in range(n):
        take = np.concatenate([idx[g] for g in rng.choice(keys, len(keys))])
        if len(np.unique(y[take])) == 2:
            out.append(roc_auc_score(y[take], s[take]))
    return [round(float(np.percentile(out, 2.5)), 3), round(float(np.percentile(out, 97.5)), 3)]
