"""SliceReader adapter: one DICOM file of a CT scan, prepared the way Sybil prepares it. Nothing is written to disk."""
from __future__ import annotations

import io

import cv2
import numpy as np
import pydicom
from pydicom.pixels import apply_modality_lut

from tala.chest.domain.errors import UnreadableSlice
from tala.chest.domain.model import Patient, Slice

# Sybil's: what it shows of the densities (the lungs), then the mean and spread of its training images.
WINDOW_CENTER, WINDOW_WIDTH = -600, 1500
MEAN, STD = 128.1722, 87.1849
SIDE = 256
HORIZONTAL = (1, 0, 0, 0, 1, 0)


def _text(header: pydicom.Dataset, tag: str) -> str:
    value = header.get(tag)
    return " ".join(str(value).replace("^", " ").split())[:200] if value is not None else ""


def _date(header: pydicom.Dataset, tag: str) -> str:
    """20100718 -> 2010-07-18; "" when it is not a date."""
    value = _text(header, tag)
    return f"{value[:4]}-{value[4:6]}-{value[6:8]}" if len(value) == 8 and value.isdigit() else ""


def _check(header: pydicom.Dataset) -> None:
    if _text(header, "Modality").upper() != "CT":
        raise UnreadableSlice("Ce fichier n'est pas une image de scanner.")
    if int(header.get("NumberOfFrames") or 1) > 1:
        raise UnreadableSlice("Ce fichier contient plusieurs coupes : exportez le scanner avec un fichier par coupe.")
    if any(header.get(tag) in (None, "") for tag in
           ("ImagePositionPatient", "ImageOrientationPatient", "PixelSpacing", "SliceThickness", "SeriesInstanceUID",
            "SOPInstanceUID")):
        raise UnreadableSlice("Ce fichier n'indique pas la position ou l'épaisseur de la coupe.")
    if not np.allclose([float(v) for v in header.ImageOrientationPatient], HORIZONTAL, atol=0.1):
        raise UnreadableSlice("Ce n'est pas une coupe horizontale.")


def prepare(densities: np.ndarray) -> np.ndarray:
    """From Hounsfield units to what the network reads."""
    shown = ((densities.astype(np.float64) - (WINDOW_CENTER - 0.5)) / (WINDOW_WIDTH - 1) + 0.5) * 65535
    grey = np.clip(shown, 0, 65535) // 256
    return ((cv2.resize(grey, (SIDE, SIDE), interpolation=cv2.INTER_LINEAR) - MEAN) / STD).astype(np.float32)


class DicomSliceReader:
    def read(self, name: str, data: bytes) -> Slice:
        try:
            header = pydicom.dcmread(io.BytesIO(data))
        except Exception as exc:
            raise UnreadableSlice("Ce n'est pas un fichier DICOM lisible.") from exc
        try:
            _check(header)
            rows, columns = (float(v) for v in header.PixelSpacing)
            return Slice(
                name=name, uid=str(header.SOPInstanceUID), series=str(header.SeriesInstanceUID),
                position=float(header.ImagePositionPatient[2]), pixel_spacing=(rows, columns),
                thickness=float(header.SliceThickness),
                pixels=prepare(apply_modality_lut(header.pixel_array, header)),
                patient=Patient(_text(header, "PatientName"), _text(header, "PatientID"),
                                _date(header, "PatientBirthDate"), _date(header, "StudyDate")),
                body_part=_text(header, "BodyPartExamined"), contrast=bool(_text(header, "ContrastBolusAgent")),
            )
        except UnreadableSlice:
            raise
        except Exception as exc:
            raise UnreadableSlice("Impossible de lire l'image contenue dans ce fichier DICOM.") from exc
