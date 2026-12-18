"""Use cases of the breast context."""
from __future__ import annotations

import threading
from dataclasses import dataclass, replace

import numpy as np

from tala.breast.domain.errors import LabelsNeeded, MixedPatients, NothingToAnalyse, TooManyImages, UnreadableImage
from tala.breast.domain.model import (
    AlertPolicy,
    BreastVerdict,
    DemoCase,
    Mammogram,
    PatientDetails,
    ViewAssessment,
    ViewLabel,
)
from tala.breast.domain.ports import CancerDetector, DemoCaseCatalog, MammogramDecoder

MAX_IMAGES = 4


@dataclass(frozen=True)
class AnalysisReport:
    assessments: list[ViewAssessment]
    verdicts: list[BreastVerdict]
    problems: list[tuple[str, str]]  # (file name, reason) for files that could not be read
    policy: AlertPolicy
    model_name: str
    demo_case: DemoCase | None = None
    patient: PatientDetails | None = None  # as the files say; None when none of them says


@dataclass(frozen=True)
class Inspection:
    """What one file shows, read before any analysis so that the app can put it in its place."""

    name: str
    mammogram: Mammogram | None  # None when it cannot be read
    problem: str = ""


def inspect(decoder: MammogramDecoder, uploads: list[tuple[str, bytes]]) -> list[Inspection]:
    """Each file's breast and view, when it says them. No model: only the decoder."""
    if len(uploads) > MAX_IMAGES:
        raise TooManyImages(f"Importez au plus {MAX_IMAGES} images à la fois.")
    inspections = []
    for name, data in uploads:
        try:
            inspections.append(Inspection(name, decoder.decode(name, data)))
        except UnreadableImage as exc:
            inspections.append(Inspection(name, None, str(exc)))
    return inspections


class AnalyzeMammograms:
    """Decode up to four images, run the detector on each, and decide per breast."""

    def __init__(self, decoder: MammogramDecoder, detector: CancerDetector, policy: AlertPolicy):
        self._decoder = decoder
        self._detector = detector
        self._policy = policy
        self._lock = threading.Lock()  # one inference at a time: the GPU is shared

    def execute(self, uploads: list[tuple[str, bytes]], labels: dict[int, ViewLabel] | None = None) -> AnalysisReport:
        """`labels` (by position in `uploads`) says what an image shows when its file does not."""
        if len(uploads) > MAX_IMAGES:
            raise TooManyImages(f"Importez au plus {MAX_IMAGES} images à la fois.")
        mammograms, problems, unlabelled = [], [], []
        for position, (name, data) in enumerate(uploads):
            try:
                mammogram = self._decoder.decode(name, data)
            except UnreadableImage as exc:
                problems.append((name, str(exc)))
                continue
            twin = next((m for m in mammograms if np.array_equal(m.pixels, mammogram.pixels)), None)
            if twin is not None:
                problems.append((name, f"Même image que {twin.name}. Ajoutez l'autre vue de ce sein."))
                continue
            if _needs_label(mammogram):
                label = (labels or {}).get(position)
                if label is None:
                    unlabelled.append((position, mammogram))
                else:
                    mammogram = replace(mammogram, laterality=mammogram.laterality or label.laterality,
                                        view=mammogram.view or label.view)
            mammograms.append(mammogram)
        patient = _one_patient(mammograms)  # before anything else is asked
        if unlabelled:  # asked before the slow part
            raise LabelsNeeded(unlabelled)

        assessments = []
        for mammogram in mammograms:
            with self._lock:
                findings = self._detector.assess(mammogram)
            assessments.append(ViewAssessment(mammogram, findings))
        if not assessments:
            raise NothingToAnalyse("Aucun fichier n'a pu être lu.", problems)
        return AnalysisReport(
            assessments=assessments,
            verdicts=self._policy.verdicts(assessments),
            problems=problems,
            policy=self._policy,
            model_name=self._detector.model_name,
            patient=patient,
        )


def _one_patient(mammograms: list[Mammogram]) -> PatientDetails | None:
    known = [m for m in mammograms if m.patient is not None and m.patient.known]
    for m in known[1:]:
        if not m.patient.same_person(known[0].patient):
            first, other = known[0].patient, m.patient
            raise MixedPatients(
                f"Ces images ne sont pas de la même patiente : {known[0].name} ({first.number or first.name}) et "
                f"{m.name} ({other.number or other.name}). Analysez chaque patiente séparément.")
    return known[0].patient if known else None


def _needs_label(mammogram: Mammogram) -> bool:
    """Without both, we cannot tell whether the exam is complete. Pictures never say them; DICOM files usually do."""
    return mammogram.laterality is None or mammogram.view is None


class RunDemoCase:
    """Analyse one of the confirmed demo cases; the report carries its ground truth."""

    def __init__(self, catalog: DemoCaseCatalog, analyze: AnalyzeMammograms):
        self._catalog = catalog
        self._analyze = analyze

    def list(self) -> list[DemoCase]:
        return self._catalog.list()

    def execute(self, case_id: str) -> AnalysisReport:
        case = self._catalog.get(case_id)
        uploads = [(file.split("/")[-1], self._catalog.read_file(case, file)) for file in case.files]
        report = self._analyze.execute(uploads)
        return AnalysisReport(**{**report.__dict__, "demo_case": case})
