"""Ports: what the chest context needs from the outside world. Infrastructure provides the adapters."""
from __future__ import annotations

from typing import Protocol

from tala.chest.domain.model import ChestScan, LungCancerRisk, Slice


class SliceReader(Protocol):
    def read(self, name: str, data: bytes) -> Slice:
        """Raises UnreadableSlice."""
        ...


class RiskModel(Protocol):
    model_name: str
    population: str  # on whom it was made, in French: shown with every result

    def assess(self, scan: ChestScan) -> LungCancerRisk:
        ...
