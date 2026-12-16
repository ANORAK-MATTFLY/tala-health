"""Anonymised copies of mammograms, for training.

Nothing of the DICOM file is kept but its pixels: the result is a plain grayscale image of the breast, at the size the
model uses. Names and dates are often written on the image itself, beside the breast: everything that does not touch the
breast is painted black. Text over the breast cannot be removed this way: a person checks each image at TALA Central.
"""
from __future__ import annotations

import base64
import io
from dataclasses import replace

import numpy as np
import pydicom
from PIL import Image

from tala.breast.domain.errors import UnreadableImage
from tala.breast.domain.model import Mammogram, SourceFormat, ViewLabel
from tala.breast.domain.ports import MammogramDecoder

ABOVE_BACKGROUND = 3  # of 255. The edge of the breast is hardly brighter than the background, and must be kept


def keep_breast_only(pixels: np.ndarray) -> np.ndarray:
    import cv2

    def disc(size: int) -> np.ndarray:
        return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))

    background = np.percentile(pixels, 1)
    bright = (cv2.GaussianBlur(pixels, (5, 5), 0) > background + ABOVE_BACKGROUND).astype(np.uint8)
    opened = cv2.morphologyEx(bright, cv2.MORPH_OPEN, disc(25))  # cuts what is thin: text that touches the skin
    count, labels, stats, _ = cv2.connectedComponentsWithStats(opened)
    if count < 2:
        raise UnreadableImage("Aucun sein n'a été trouvé sur cette image.")
    largest = (labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    # Its outline, filled: dark areas inside the breast stay.
    outline, _ = cv2.findContours(largest, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    breast = cv2.drawContours(np.zeros_like(largest), outline, -1, 1, cv2.FILLED)
    return np.where(cv2.dilate(breast, disc(15)) > 0, pixels, 0).astype(np.uint8)


def prepare(decoder: MammogramDecoder, uploads: list[tuple[str, bytes]], labels: dict[int, ViewLabel]) -> list[dict]:
    """Side, view and PNG (base64) of each DICOM. Other files are left out: photos may show anything."""
    prepared = []
    for position, (name, data) in enumerate(uploads):
        try:
            mammogram = decoder.decode(name, data)
            if mammogram.source_format is not SourceFormat.DICOM or _has_text(data):
                continue
            pixels = keep_breast_only(mammogram.pixels)
        except UnreadableImage:
            continue
        mammogram = _labelled(mammogram, labels.get(position))
        if mammogram.laterality is None or mammogram.view is None:
            continue
        file = io.BytesIO()
        Image.fromarray(pixels, "L").save(file, format="PNG")
        prepared.append({"side": mammogram.laterality.value, "view": mammogram.view.value,
                         "png": base64.b64encode(file.getvalue()).decode()})
    return prepared


def _has_text(data: bytes) -> bool:
    """The file itself says that the patient's details are written on the image."""
    header = pydicom.dcmread(io.BytesIO(data), stop_before_pixels=True, force=True)
    return str(header.get("BurnedInAnnotation", "")).upper() == "YES"


def _labelled(mammogram: Mammogram, label: ViewLabel | None) -> Mammogram:
    if label is None:
        return mammogram
    return replace(mammogram, laterality=mammogram.laterality or label.laterality, view=mammogram.view or label.view)
