"""HTTP response models: the contract with the frontend (frontend/js/app.js)."""
from __future__ import annotations

from pydantic import BaseModel


class ViewResult(BaseModel):
    name: str
    view: str  # e.g. "R CC", "L", "" when unknown
    side: str  # "L", "R" or ""
    kind: str  # "dicom" or "image"
    warnings: list[str]
    cancer: float
    mass: float
    calcification: float
    cancer_rate_in_study: float | None = None  # share of views with a similar score that showed cancer in the study
    image: str  # PNG data URL of the prepared mammogram
    overlay: str  # PNG data URL with the heatmap


class BreastResult(BaseModel):
    side: str
    views: int
    score: float
    flagged: bool
    names: list[str]
    cancer_rate_in_study: float | None = None  # share of breasts with a similar result that had cancer in the study


class Problem(BaseModel):
    name: str
    problem: str


class Evaluation(BaseModel):
    threshold: float
    sensitivity: float
    specificity: float
    flagged_benign: float
    auc_malignant_vs_normal: float
    auc_malignant_vs_benign: float
    dataset: str
    n: dict[str, int]
    study_prevalence: float | None = None  # share of breasts with cancer in the evaluation study


class Truth(BaseModel):
    label: str
    side: str
    age: int
    abnormality: str


class DemoCaseOut(BaseModel):
    id: str
    title: str
    subtitle: str
    source: str
    selection: str


class DemoCaseResult(DemoCaseOut):
    truth: Truth


class AnalysisOut(BaseModel):
    results: list[ViewResult]
    breasts: list[BreastResult]
    problems: list[Problem]
    evaluation: Evaluation
    model: str
    case: DemoCaseResult | None = None
