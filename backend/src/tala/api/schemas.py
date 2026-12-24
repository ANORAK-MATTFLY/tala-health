"""Shape of the JSON responses: the contract with the desktop client (client/lib/features/breast/domain/models.dart)."""
from __future__ import annotations

from typing import NotRequired, TypedDict


class SignedIn(TypedDict):
    name: str
    role: str  # accounts.models.Role
    warning: NotRequired[str]  # at login: something to fix, which does not stop the work


class AccountOut(SignedIn):
    id: int
    active: bool
    locked: bool  # after too many wrong PINs


class EventOut(TypedDict):
    at: str  # ISO 8601, with its time zone
    action: str  # in French
    who: str
    about: str
    computer: str


class LoginOut(TypedDict):
    token: str  # sent back as `Authorization: Bearer <token>`
    account: SignedIn


class ViewResult(TypedDict):
    name: str
    view: str  # e.g. "R CC", "L", "" when unknown
    side: str  # "L", "R" or ""
    kind: str  # "dicom" or "image"
    warnings: list[str]
    cancer: float
    mass: float
    calcification: float
    cancer_rate_in_study: float | None  # share of views with a similar score that showed cancer in the study
    image: str  # PNG data URL of the prepared mammogram
    overlay: str  # PNG data URL with the heatmap


class BreastResult(TypedDict):
    side: str
    views: int
    score: float
    flagged: bool
    outcome: str  # "suspicious", "no_sign" or "incomplete" (one view, nothing suspicious: not a result)
    names: list[str]
    cancer_rate_in_study: float | None  # share of breasts with a similar result that had cancer in the study


class Problem(TypedDict):
    name: str
    problem: str


class InspectedImage(TypedDict):
    """What a file shows, before any analysis (POST /api/breast/views)."""

    name: str
    side: str  # "L" or "R" when the file says it, else ""
    view: str  # "CC" or "MLO" when the file says it, else ""
    kind: str  # "dicom" or "image"
    preview: str  # PNG data URL: the app cannot show a DICOM itself. "" when the file cannot be read
    problem: str  # why it cannot be read, else ""


class ImageToLabel(TypedDict):
    """An image whose view, and perhaps breast, the user must name (422 with `labels_needed`)."""

    position: int  # in the files sent
    name: str
    side: str  # "L" or "R" when the file says it, else ""
    preview: str  # PNG data URL: the app cannot show a DICOM itself


class Evaluation(TypedDict):
    threshold: float
    sensitivity: float
    specificity: float
    flagged_benign: float
    auc_malignant_vs_normal: float
    auc_malignant_vs_benign: float
    dataset: str
    patients: str  # who they were, in French
    african_patients: bool
    n: dict[str, int]
    views_disagree: float | None  # share of cancers suspicious on one view only
    study_prevalence: float | None  # share of breasts with cancer in the evaluation study


class Truth(TypedDict):
    label: str
    side: str
    age: int
    abnormality: str


class DemoCaseOut(TypedDict):
    id: str
    title: str
    subtitle: str
    source: str
    selection: str


class DemoCaseResult(DemoCaseOut):
    truth: Truth


class PatientOut(TypedDict):
    """Never sent to TALA Central."""

    name: str
    number: str
    birth_date: str  # 2026-12-17, or ""
    study_date: str
    accession_number: str
    study_uid: str


class RiskInYears(TypedDict):
    years: int  # within how many years a lung cancer would be found
    risk: float  # 0 to 1


class ChestPatient(TypedDict):
    name: str
    number: str
    birth_date: str  # 2026-12-17, or ""
    study_date: str


class ChestAnalysisOut(TypedDict):
    """A chest CT scan (POST /api/chest/analyses). No alert: no threshold was measured."""

    patient: ChestPatient | None  # as the files say
    slices: int
    risks: list[RiskInYears]
    warnings: list[str]
    problems: list[Problem]  # the files left out
    model: str
    population: str  # on whom the model was made, in French: to show with the result


class AnalysisOut(TypedDict):
    exam: NotRequired[str]  # its identifier, to give an opinion on it; not for a demo case
    saved: NotRequired[bool]  # in this computer's history
    patient: PatientOut | None  # as the files say
    results: list[ViewResult]
    breasts: list[BreastResult]
    problems: list[Problem]
    evaluation: Evaluation
    model: str
    case: DemoCaseResult | None
