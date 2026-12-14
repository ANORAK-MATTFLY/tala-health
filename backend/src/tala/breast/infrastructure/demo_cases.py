"""DemoCaseCatalog adapter: cases stored as files under artifacts/demo_cases (built by research/cmmd)."""
from __future__ import annotations

import json
from pathlib import Path

from tala.breast.domain.errors import UnknownDemoCase
from tala.breast.domain.model import BiopsyResult, DemoCase, GroundTruth, Laterality


class FileSystemDemoCaseCatalog:
    def __init__(self, root: Path):
        self._root = root

    def list(self) -> list[DemoCase]:
        index = self._root / "cases.json"
        if not index.exists():
            return []
        return [self._parse(c) for c in json.loads(index.read_text())]

    def get(self, case_id: str) -> DemoCase:
        for case in self.list():
            if case.id == case_id:
                return case
        raise UnknownDemoCase("Cas de démonstration inconnu.")

    def read_file(self, case: DemoCase, file: str) -> bytes:
        path = (self._root / file).resolve()
        if self._root.resolve() not in path.parents:
            raise UnknownDemoCase("Fichier de démonstration invalide.")
        return path.read_bytes()

    @staticmethod
    def _parse(raw: dict) -> DemoCase:
        t = raw["truth"]
        return DemoCase(
            id=raw["id"], title=raw["title"], subtitle=raw["subtitle"], files=tuple(raw["files"]),
            truth=GroundTruth(BiopsyResult(t["label"]), Laterality(t["side"]), int(t["age"]), t.get("abnormality", "")),
            source=raw["source"], selection=raw.get("selection", ""),
        )
