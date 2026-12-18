"""Breast imaging domain: mammograms, what a detector finds on them, and the verdict per breast.

Pure Python: no web framework, no ML library. numpy arrays carry pixel data and heatmaps.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np


class Laterality(StrEnum):
    LEFT = "L"
    RIGHT = "R"


class View(StrEnum):
    CC = "CC"
    MLO = "MLO"


class SourceFormat(StrEnum):
    DICOM = "dicom"
    PICTURE = "picture"  # PNG, JPEG, phone photo: no metadata, not validated


@dataclass(frozen=True)
class PatientDetails:
    """Who an exam is about, as the file says. Dates are written 2026-12-17; "" when unknown."""

    name: str = ""
    number: str = ""  # the hospital's number for the patient
    birth_date: str = ""
    study_date: str = ""
    accession_number: str = ""
    study_uid: str = ""

    @property
    def known(self) -> bool:
        return bool(self.name or self.number)

    def same_person(self, other: PatientDetails) -> bool:
        """By number when both have one, otherwise by name. Unknown on either side: nothing contradicts it."""
        if self.number and other.number:
            return self.number == other.number
        if self.name and other.name:
            return " ".join(self.name.casefold().split()) == " ".join(other.name.casefold().split())
        return True


@dataclass(frozen=True)
class Mammogram:
    """One view, already prepared for analysis: the breast cropped and resized to the detector's input size."""

    name: str
    pixels: np.ndarray  # 2-D uint8, height x width
    source_format: SourceFormat
    laterality: Laterality | None = None
    view: View | None = None
    warnings: tuple[str, ...] = ()
    patient: PatientDetails | None = None  # DICOM files only

    def __post_init__(self) -> None:
        if self.pixels.ndim != 2:
            raise ValueError("Mammogram pixels must be a 2-D grayscale array.")


@dataclass(frozen=True)
class ViewLabel:
    """Which breast and view an image shows, given by the user when the file does not say."""

    laterality: Laterality
    view: View


@dataclass(frozen=True)
class Probability:
    value: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.value <= 1.0:
            raise ValueError(f"Probability out of range: {self.value}")

    def __float__(self) -> float:
        return self.value


@dataclass(frozen=True)
class Findings:
    """What a detector reports for one mammogram."""

    cancer: Probability
    mass: Probability
    calcification: Probability
    heatmap: np.ndarray  # 2-D, values in [0, 1]: where the cancer score comes from


@dataclass(frozen=True)
class ViewAssessment:
    mammogram: Mammogram
    findings: Findings


@dataclass(frozen=True)
class StudyCalibration:
    """Translates a score into "share of breasts with this score that had cancer in the evaluation study".

    That share depends on how common cancer was in the study (`prevalence`): it is NOT a woman's risk in a screening
    population, where cancer is far rarer. Always show it together with the prevalence.
    """

    points: tuple[tuple[float, float], ...]  # (score, share), score ascending
    prevalence: float

    def cancer_rate(self, score: float) -> float:
        pts = self.points
        if score <= pts[0][0]:
            return pts[0][1]
        if score >= pts[-1][0]:
            return pts[-1][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
            if x0 <= score <= x1:
                return y0 if x1 == x0 else y0 + (y1 - y0) * (score - x0) / (x1 - x0)
        return pts[-1][1]


class Outcome(StrEnum):
    SUSPICIOUS = "suspicious"
    NO_SIGN = "no_sign"
    INCOMPLETE = "incomplete"  # nothing suspicious, but without both views that is not a result


@dataclass(frozen=True)
class BreastVerdict:
    """The decision for one breast: the mean cancer score over its views, compared with the alert threshold."""

    laterality: Laterality | None
    assessments: tuple[ViewAssessment, ...]
    score: float
    suspicious: bool
    complete: bool  # both views (CC and MLO) were analysed
    cancer_rate_in_study: float | None = None  # see StudyCalibration

    @property
    def outcome(self) -> Outcome:
        """An alert counts even on one view. "No sign" needs both: each view can hide what the other shows."""
        if self.suspicious:
            return Outcome.SUSPICIOUS
        return Outcome.NO_SIGN if self.complete else Outcome.INCOMPLETE


@dataclass(frozen=True)
class PerformanceSummary:
    """How the detector performed when the threshold was chosen; shown next to every result."""

    dataset: str
    auc_cancer_vs_normal: float
    auc_cancer_vs_benign: float
    sensitivity: float
    specificity: float
    benign_flagged: float
    views_disagree: float | None = None  # share of cancers where one view passes the threshold and the other does not
    counts: dict[str, int] = field(default_factory=dict)
    patients: str = ""  # who they were, in French for the app
    african_patients: bool = False


@dataclass(frozen=True)
class AlertPolicy:
    """Turns view assessments into per-breast verdicts.

    Views of the same breast are averaged, the way the threshold was set during evaluation. A view whose side is
    unknown (PNG/JPEG) counts as its own breast.
    """

    threshold: float
    performance: PerformanceSummary
    calibration: StudyCalibration | None = None  # breast score -> share with cancer in the study
    view_calibration: StudyCalibration | None = None  # single-view score -> share with cancer in the study

    def view_cancer_rate(self, assessment: ViewAssessment) -> float | None:
        if self.view_calibration is None:
            return None
        return self.view_calibration.cancer_rate(assessment.findings.cancer.value)

    def verdicts(self, assessments: list[ViewAssessment]) -> list[BreastVerdict]:
        groups: dict[object, list[ViewAssessment]] = {}
        for i, a in enumerate(assessments):
            key = a.mammogram.laterality or f"unknown-{i}"
            groups.setdefault(key, []).append(a)
        verdicts = []
        for views in groups.values():
            complete = _has_both_views(views)
            # A breast's calibration was measured on two views, so a lone view uses the one measured on single views.
            calibration = self.calibration if complete else self.view_calibration
            score = float(np.mean([v.findings.cancer.value for v in views]))
            verdicts.append(BreastVerdict(
                laterality=views[0].mammogram.laterality,
                assessments=tuple(views),
                score=score,
                suspicious=score > self.threshold,
                complete=complete,
                cancer_rate_in_study=calibration.cancer_rate(score) if calibration else None,
            ))
        return verdicts


def _has_both_views(assessments: list[ViewAssessment]) -> bool:
    """Two different views, both named: an image that does not say its view proves nothing."""
    return {View.CC, View.MLO} <= {a.mammogram.view for a in assessments}


class BiopsyResult(StrEnum):
    MALIGNANT = "Malignant"
    BENIGN = "Benign"
    NORMAL = "Normal"  # no reported finding


@dataclass(frozen=True)
class GroundTruth:
    result: BiopsyResult
    laterality: Laterality
    age: int
    abnormality: str = ""


@dataclass(frozen=True)
class DemoCase:
    """A public, biopsy-confirmed case used to demonstrate the detector."""

    id: str
    title: str
    subtitle: str
    files: tuple[str, ...]
    truth: GroundTruth
    source: str
    selection: str
