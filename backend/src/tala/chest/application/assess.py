"""Use case of the chest context."""
from __future__ import annotations

import threading
from dataclasses import dataclass

from tala.chest.domain.errors import UnreadableSlice, UnsuitableScan
from tala.chest.domain.model import ChestScan, LungCancerRisk
from tala.chest.domain.ports import RiskModel, SliceReader


@dataclass(frozen=True)
class ChestReport:
    scan: ChestScan
    risk: LungCancerRisk
    problems: list[tuple[str, str]]  # (file name, reason) for the files left out
    model_name: str
    population: str


class AssessChestScan:
    """Read the slices of one chest CT scan, check that they make a complete one, and give the risk of lung cancer."""

    def __init__(self, reader: SliceReader, model: RiskModel):
        self._reader = reader
        self._model = model
        self._lock = threading.Lock()  # one at a time: each takes several GB of memory

    def execute(self, uploads: list[tuple[str, bytes]]) -> ChestReport:
        slices, problems = [], []
        for name, data in uploads:
            try:
                slices.append(self._reader.read(name, data))
            except UnreadableSlice as exc:  # a CT folder also holds an index, and views from the front or the side
                problems.append((name, str(exc)))
        try:
            scan = ChestScan.from_slices(slices)
        except UnsuitableScan as exc:
            raise UnsuitableScan(str(exc), problems) from exc
        with self._lock:
            risk = self._model.assess(scan)
        return ChestReport(scan, risk, problems, self._model.model_name, self._model.population)
