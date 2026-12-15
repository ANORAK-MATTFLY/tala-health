"""Test doubles for the breast context's ports."""
from __future__ import annotations

import zlib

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
    View,
)

PERFORMANCE = PerformanceSummary("test set", 0.78, 0.78, 0.47, 0.9, 0.11, {"Malignant": 1})


def policy(threshold: float = 0.5) -> AlertPolicy:
    return AlertPolicy(threshold, PERFORMANCE)


def mammogram(name: str = "a.dcm", side: Laterality | None = Laterality.LEFT, view: View | None = None) -> Mammogram:
    return Mammogram(name, np.zeros((16, 8), dtype=np.uint8), SourceFormat.DICOM, laterality=side, view=view)


class FakeDecoder:
    """Names encode the side: 'L*.dcm' left, 'R*.dcm' right, '*.png' unknown, 'bad*' unreadable. '1', '2', 'CC' or
    'MLO' in the name gives the view (1 is CC, 2 is MLO). The pixels depend on the name, and 'copy of X' has
    those of X."""

    def decode(self, name: str, data: bytes) -> Mammogram:
        if name.startswith("bad"):
            raise UnreadableImage("illisible")
        side = {"L": Laterality.LEFT, "R": Laterality.RIGHT}.get(name[0]) if name.endswith(".dcm") else None
        fmt = SourceFormat.DICOM if name.endswith(".dcm") else SourceFormat.PICTURE
        view = next((v for v, n in ((View.CC, "1"), (View.MLO, "2")) if v.value in name or n in name), None)
        pixels = np.full((16, 8), zlib.crc32(name.removeprefix("copy of ").encode()) % 256, dtype=np.uint8)
        return Mammogram(name, pixels, fmt, laterality=side, view=view)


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
