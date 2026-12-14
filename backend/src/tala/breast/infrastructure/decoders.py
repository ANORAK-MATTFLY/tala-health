"""MammogramDecoder adapter: DICOM through Mammo-FM's preprocessor, PNG/JPEG through a simple breast crop.

Both produce the 1520x912 grayscale crop the detector was trained on. Uploads stay in memory except for the
moment a DICOM passes through a temporary file, deleted at once, because Mammo-FM's reader takes a path.
"""
from __future__ import annotations

import io
import tempfile

import numpy as np
import pydicom
from PIL import Image, ImageOps, UnidentifiedImageError

from tala.breast.domain.errors import UnreadableImage
from tala.breast.domain.model import Laterality, Mammogram, SourceFormat, View

INPUT_SIZE = (912, 1520)  # PIL (width, height)
PICTURE_WARNING = "Image non DICOM : le modèle a été entraîné et testé uniquement sur des mammographies DICOM."


def _is_dicom(name: str, data: bytes) -> bool:
    return (len(data) > 132 and data[128:132] == b"DICM") or name.lower().endswith((".dcm", ".dicom"))


class MammoFmDecoder:
    def decode(self, name: str, data: bytes) -> Mammogram:
        if _is_dicom(name, data):
            return self._decode_dicom(name, data)
        return self._decode_picture(name, data)

    def _decode_dicom(self, name: str, data: bytes) -> Mammogram:
        try:
            header = pydicom.dcmread(io.BytesIO(data), stop_before_pixels=True, force=True)
        except Exception as exc:
            raise UnreadableImage("Fichier DICOM illisible.") from exc
        if str(header.get("PresentationIntentType", "")).upper() == "FOR PROCESSING":
            raise UnreadableImage("Image « For Processing » (brute) : utilisez l'image « For Presentation ».")
        import mammofm  # heavy import, kept local to this adapter

        try:
            with tempfile.NamedTemporaryFile(suffix=".dcm") as tmp:
                tmp.write(data)
                tmp.flush()
                image = mammofm.preprocess(tmp.name)
        except Exception as exc:
            raise UnreadableImage("Impossible de lire l'image contenue dans ce fichier DICOM.") from exc
        side = str(header.get("ImageLaterality", "") or "").upper()
        view = str(header.get("ViewPosition", "") or "").upper()
        return Mammogram(
            name=name,
            pixels=np.asarray(image.convert("L").resize(INPUT_SIZE, Image.BILINEAR), dtype=np.uint8),
            source_format=SourceFormat.DICOM,
            laterality=Laterality(side) if side in ("L", "R") else None,
            view=View.MLO if view in ("MLO", "ML") else View.CC if view == "CC" else None,
        )

    def _decode_picture(self, name: str, data: bytes) -> Mammogram:
        try:
            picture = Image.open(io.BytesIO(data))
            picture.load()
        except (UnidentifiedImageError, OSError) as exc:
            raise UnreadableImage(
                "Ni un fichier DICOM ni une image lisible. Enregistrez les photos en JPEG ou PNG.") from exc
        gray = np.asarray(ImageOps.exif_transpose(picture).convert("L"), dtype=np.float32)
        # Crop to the breast: drop the dark background around it, like Mammo-FM's DICOM converter.
        mask = gray > max(10.0, float(np.percentile(gray, 5)) + 10.0)
        if mask.any():
            rows, cols = np.where(mask.any(1))[0], np.where(mask.any(0))[0]
            gray = gray[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
        resized = Image.fromarray(gray.astype(np.uint8)).resize(INPUT_SIZE, Image.BILINEAR)
        return Mammogram(
            name=name,
            pixels=np.asarray(resized, dtype=np.uint8),
            source_format=SourceFormat.PICTURE,
            warnings=(PICTURE_WARNING,),
        )
