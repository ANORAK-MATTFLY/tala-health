"""Load the alert policy (threshold + measured performance) from the model card written by the evaluation.

The card lives in backend/config/models/ and is versioned with the code: changing the threshold is a reviewed
change, produced by research/cmmd/evaluate.py.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from tala.breast.domain.model import AlertPolicy, PerformanceSummary, StudyCalibration


class WrongModelCard(Exception):
    """The threshold was measured with another model: the alerts would be wrong."""


def load_alert_policy(card_path: Path, cancer_head: Path | None = None) -> AlertPolicy:
    """`cancer_head`: the re-trained last layer in use, if any (research/finetune/adapt_to_site.py). Its scores have
    another scale, so it only goes with its own card."""
    card = json.loads(card_path.read_text())
    expected = card["model"].get("adapted_head_sha256")
    used = hashlib.sha256(cancer_head.read_bytes()).hexdigest() if cancer_head else None
    if used != expected:
        original = "the original model"
        raise WrongModelCard(f"{card_path.name} was made for {card['model'].get('adapted_head', original)}, "
                             f"not for {cancer_head.name if cancer_head else original}. "
                             "TALA_CANCER_HEAD and TALA_MODEL_CARD must come from the same training.")
    op, perf = card["operating_point"], card["performance"]
    return AlertPolicy(
        calibration=_calibration(card.get("calibration")),
        view_calibration=_calibration(card.get("view_calibration")),
        threshold=float(op["threshold"]),
        performance=PerformanceSummary(
            dataset=card["evaluation"]["dataset"],
            patients=card["evaluation"].get("patients", "base publique CMMD, patientes chinoises"),
            african_patients=bool(card["evaluation"].get("african_patients", False)),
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
