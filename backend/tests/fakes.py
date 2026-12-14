"""Test doubles for the breast context's ports."""
from __future__ import annotations

import numpy as np

from tala.breast.domain.errors import UnknownDemoCase, UnreadableImage
from tala.breast.domain.model import (
    AlertPolicy,
    BiopsyResult,
    DemoCase,
    Findings,
    GroundTruth,
    Laterality,
    Mammogram,
    PerformanceSummary,
    Probability,
    SourceFormat,
)

PERFORMANCE = PerformanceSummary("test set", 0.78, 0.78, 0.47, 0.9, 0.11, {"Malignant": 1})


def policy(threshold: float = 0.5) -> AlertPolicy:
    return AlertPolicy(threshold, PERFORMANCE)


def mammogram(name: str = "a.dcm", side: Laterality | None = Laterality.LEFT) -> Mammogram:
    return Mammogram(name, np.zeros((16, 8), dtype=np.uint8), SourceFormat.DICOM, laterality=side)


class FakeDecoder:
    """Names encode the side: 'L*.dcm' left, 'R*.dcm' right, '*.png' unknown, 'bad*' unreadable."""

    def decode(self, name: str, data: bytes) -> Mammogram:
        if name.startswith("bad"):
            raise UnreadableImage("illisible")
        side = {"L": Laterality.LEFT, "R": Laterality.RIGHT}.get(name[0]) if name.endswith(".dcm") else None
        fmt = SourceFormat.DICOM if name.endswith(".dcm") else SourceFormat.PICTURE
        return Mammogram(name, np.full((16, 8), 100, dtype=np.uint8), fmt, laterality=side)


class FakeDetector:
    """Cancer probability is the upload's first byte / 255."""

    model_name = "fake"

    def __init__(self):
        self.scores: dict[str, float] = {}

    def assess(self, mammogram: Mammogram) -> Findings:
        p = self.scores.get(mammogram.name, 0.1)
        return Findings(Probability(p), Probability(0.0), Probability(0.0), np.zeros((4, 2)))


class FakeCatalog:
    def __init__(self):
        self.case = DemoCase(
            id="A", title="Cas A", subtitle="Sein gauche", files=("A/L1.dcm", "A/L2.dcm"),
            truth=GroundTruth(BiopsyResult.MALIGNANT, Laterality.LEFT, 49, "mass"), source="test", selection="test",
        )

    def list(self) -> list[DemoCase]:
        return [self.case]

    def get(self, case_id: str) -> DemoCase:
        if case_id != "A":
            raise UnknownDemoCase("inconnu")
        return self.case

    def read_file(self, case: DemoCase, file: str) -> bytes:
        return b"x"
