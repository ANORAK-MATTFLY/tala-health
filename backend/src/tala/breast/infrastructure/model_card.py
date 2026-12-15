"""Load the alert policy (threshold + measured performance) from the model card written by the evaluation.

The card lives in backend/config/models/ and is versioned with the code: changing the threshold is a reviewed
change, produced by research/cmmd/evaluate.py.
"""
from __future__ import annotations

import json
from pathlib import Path

from tala.breast.domain.model import AlertPolicy, PerformanceSummary, StudyCalibration


def load_alert_policy(card_path: Path) -> AlertPolicy:
    card = json.loads(card_path.read_text())
    op, perf = card["operating_point"], card["performance"]
    return AlertPolicy(
        calibration=_calibration(card.get("calibration")),
        view_calibration=_calibration(card.get("view_calibration")),
        threshold=float(op["threshold"]),
        performance=PerformanceSummary(
            dataset=card["evaluation"]["dataset"],
            auc_cancer_vs_normal=float(perf["auc_cancer_vs_normal"]),
            auc_cancer_vs_benign=float(perf["auc_cancer_vs_benign"]),
            sensitivity=float(op["sensitivity"]),
            specificity=float(op["specificity"]),
            benign_flagged=float(op["benign_flagged"]),
            views_disagree=op.get("views_disagree_on_cancers"),
            counts={k: int(v) for k, v in card["evaluation"]["counts"].items()},
        ),
    )


def _calibration(raw: dict | None) -> StudyCalibration | None:
    if not raw:
        return None
    return StudyCalibration(tuple((float(x), float(y)) for x, y in raw["points"]), float(raw["prevalence"]))
