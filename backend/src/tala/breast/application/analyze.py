"""Use cases of the breast context."""
from __future__ import annotations

import threading
from dataclasses import dataclass

from tala.breast.domain.errors import NothingToAnalyse, TooManyImages, UnreadableImage
from tala.breast.domain.model import AlertPolicy, BreastVerdict, DemoCase, ViewAssessment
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


class AnalyzeMammograms:
    """Decode up to four images, run the detector on each, and decide per breast."""

    def __init__(self, decoder: MammogramDecoder, detector: CancerDetector, policy: AlertPolicy):
        self._decoder = decoder
        self._detector = detector
        self._policy = policy
        self._lock = threading.Lock()  # one inference at a time: the GPU is shared

    def execute(self, uploads: list[tuple[str, bytes]]) -> AnalysisReport:
        if len(uploads) > MAX_IMAGES:
            raise TooManyImages(f"Importez au plus {MAX_IMAGES} images à la fois.")
        assessments, problems = [], []
        for name, data in uploads:
            try:
                mammogram = self._decoder.decode(name, data)
            except UnreadableImage as exc:
                problems.append((name, str(exc)))
                continue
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
        )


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
