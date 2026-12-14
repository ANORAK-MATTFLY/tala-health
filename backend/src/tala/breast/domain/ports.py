"""Ports: what the breast context needs from the outside world. Infrastructure provides the adapters."""
from __future__ import annotations

from typing import Protocol

from tala.breast.domain.model import DemoCase, Findings, Mammogram


class MammogramDecoder(Protocol):
    def decode(self, name: str, data: bytes) -> Mammogram:
        """Turn uploaded bytes into a prepared Mammogram. Raises UnreadableImage."""
        ...


class CancerDetector(Protocol):
    model_name: str

    def assess(self, mammogram: Mammogram) -> Findings:
        ...


class DemoCaseCatalog(Protocol):
    def list(self) -> list[DemoCase]:
        ...

    def get(self, case_id: str) -> DemoCase:
        """Raises UnknownDemoCase."""
        ...

    def read_file(self, case: DemoCase, file: str) -> bytes:
        ...
