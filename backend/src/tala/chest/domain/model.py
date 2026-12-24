"""Chest CT domain: the slices of a scan, whether they make one that can be analysed, and the risk of lung cancer.

Pure Python: no web framework, no ML library. numpy arrays carry pixel data.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import median

import numpy as np

from tala.chest.domain.errors import UnsuitableScan

MAX_THICKNESS_MM = 5.0  # Sybil's own limit
# Ours, not Sybil's: lungs are about 25 cm high, so anything this short leaves out a large part of them.
MIN_HEIGHT_MM = 150.0
# A gap between two slices this many times the usual one: slices are missing.
MISSING_SLICE = 1.5
CHEST_NAMES = ("CHEST", "THORAX", "LUNG", "POUMON")

CONTRAST_WARNING = ("Scanner avec produit de contraste : le modèle a été mis au point sur des scanners sans produit de "
                    "contraste.")
BODY_PART_WARNING = "Le fichier n'indique pas un scanner du thorax ({part}). Vérifiez que c'est le bon examen."


@dataclass(frozen=True)
class Patient:
    """Who the scan is about, as the files say. Dates are written 2026-12-17; "" when unknown."""

    name: str = ""
    number: str = ""  # the hospital's number for the patient
    birth_date: str = ""
    study_date: str = ""

    @property
    def known(self) -> bool:
        return bool(self.name or self.number)


@dataclass(frozen=True)
class Slice:
    """One horizontal image of the scan, already prepared for the model."""

    name: str
    uid: str
    series: str
    position: float  # height in the body, in mm
    pixel_spacing: tuple[float, float]  # mm between rows, and between columns
    thickness: float  # mm
    pixels: np.ndarray  # 2-D
    patient: Patient = Patient()
    body_part: str = ""
    contrast: bool = False


@dataclass(frozen=True)
class ChestScan:
    """One complete series, from the feet towards the head. Made by `from_slices`, which refuses the others."""

    slices: tuple[Slice, ...]
    patient: Patient | None = None
    warnings: tuple[str, ...] = ()

    @classmethod
    def from_slices(cls, slices: list[Slice]) -> ChestScan:
        ordered = sorted({s.uid: s for s in slices}.values(), key=lambda s: s.position)  # the same file sent twice
        if not ordered:
            raise UnsuitableScan("Aucune coupe de scanner n'a pu être lue.")
        _one_patient(ordered)
        series = len({s.series for s in ordered})
        if series > 1:
            raise UnsuitableScan(f"Ces fichiers contiennent {series} séries d'images. Choisissez les fichiers d'une "
                                 "seule série du thorax.")
        if len({(s.pixel_spacing, s.thickness, s.pixels.shape) for s in ordered}) > 1:
            raise UnsuitableScan("Les coupes de cette série n'ont pas toutes les mêmes dimensions.")
        first = ordered[0]
        if not 0 < first.thickness <= MAX_THICKNESS_MM:
            raise UnsuitableScan(f"Coupes trop épaisses ({first.thickness:g} mm) : il faut des coupes de "
                                 f"{MAX_THICKNESS_MM:g} mm au plus.")
        _complete(ordered)
        return cls(tuple(ordered), first.patient if first.patient.known else None, _warnings(ordered))


def _one_patient(slices: list[Slice]) -> None:
    if len({s.patient.number or s.patient.name for s in slices if s.patient.known}) > 1:
        raise UnsuitableScan("Ces images ne sont pas toutes de la même personne. Analysez chaque scanner séparément.")


def _complete(slices: list[Slice]) -> None:
    gaps = [b.position - a.position for a, b in zip(slices, slices[1:], strict=False)]
    if gaps and min(gaps) < 0.01:
        raise UnsuitableScan("Plusieurs coupes sont à la même hauteur : cette série mélange plusieurs passages.")
    if gaps and max(gaps) > MISSING_SLICE * median(gaps):
        raise UnsuitableScan("Il manque des coupes dans cette série. Exportez-la à nouveau en entier.")
    height = slices[-1].position - slices[0].position + slices[0].thickness
    if height < MIN_HEIGHT_MM:
        raise UnsuitableScan(f"Ces coupes ne couvrent que {height / 10:.0f} cm : il faut tout le thorax.")


def _warnings(slices: list[Slice]) -> tuple[str, ...]:
    found = []
    part = slices[0].body_part.upper()
    if part and not any(name in part for name in CHEST_NAMES):
        found.append(BODY_PART_WARNING.format(part=part))
    if any(s.contrast for s in slices):
        found.append(CONTRAST_WARNING)
    return tuple(found)


@dataclass(frozen=True)
class LungCancerRisk:
    """The risk of a lung cancer being found within 1 year, 2 years, and so on. There is no alert threshold: none has
    been measured on patients like ours."""

    by_year: tuple[float, ...]

    def __post_init__(self) -> None:
        if not self.by_year or not all(0.0 <= risk <= 1.0 for risk in self.by_year):
            raise ValueError(f"Not a risk for each year: {self.by_year}")
