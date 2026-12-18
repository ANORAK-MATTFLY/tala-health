"""MammogramDecoder adapter: DICOM through Mammo-FM's preprocessor, PNG/JPEG through a simple breast crop.

Both produce the 1520x912 grayscale crop the detector was trained on. Uploads stay in memory except for the
moment a DICOM passes through a temporary file, deleted at once, because Mammo-FM's reader takes a path.
"""
from __future__ import annotations

import io
import tempfile
from pathlib import Path

import numpy as np
import pydicom
from PIL import Image, ImageOps, UnidentifiedImageError

from tala.breast.domain.errors import UnreadableImage
from tala.breast.domain.model import Laterality, Mammogram, PatientDetails, SourceFormat, View
from tala.breast.infrastructure import compressed

INPUT_SIZE = (912, 1520)  # PIL (width, height)
PICTURE_WARNING = "Image non DICOM : le modèle a été entraîné et testé uniquement sur des mammographies DICOM."


def _is_dicom(name: str, data: bytes) -> bool:
    return (len(data) > 132 and data[128:132] == b"DICM") or name.lower().endswith((".dcm", ".dicom"))


# Ordinary X-ray and scanned-film labels: old mammography units sometimes use them, or leave the label empty.
VAGUE_MODALITIES = {"", "CR", "DX", "RG", "OT", "SC"}
EXAM_NAMES = {"CT": "un scanner", "MR": "une IRM", "US": "une échographie", "PT": "une TEP", "NM": "une scintigraphie"}
NO_LABEL_WARNING = "Ce fichier DICOM n'indique pas qu'il s'agit d'une mammographie. Vérifiez que c'est la bonne image."


def _check_exam_type(header: pydicom.Dataset) -> tuple[str, ...]:
    """Refuse what is labelled as another exam; return a warning when the label does not settle it."""
    modality = str(header.get("Modality", "") or "").strip().upper()
    body_part = str(header.get("BodyPartExamined", "") or "").strip().upper()
    if modality == "MG":
        return ()
    if modality not in VAGUE_MODALITIES:
        raise UnreadableImage(f"Ce fichier est {EXAM_NAMES.get(modality, f'un examen de type {modality}')}, "
                              "pas une mammographie.")
    if body_part and "BREAST" not in body_part:
        raise UnreadableImage(f"Ce fichier est une radiographie d'une autre partie du corps ({body_part}), "
                              "pas une mammographie.")
    return (NO_LABEL_WARNING,)


# Two fields can name the view: an old one with an abbreviation, and the one made for mammography with a code (SNOMED
# CT, or SNOMED RT in older files). A medio-lateral view is taken from the side like an oblique one, and counts as it.
VIEW_POSITIONS = {"CC": View.CC, "MLO": View.MLO, "ML": View.MLO}
VIEW_CODES = {
    "399162004": View.CC, "R-10242": View.CC,
    "399368009": View.MLO, "R-10226": View.MLO,
    "399260004": View.MLO, "R-10224": View.MLO,
}


def _view(header: pydicom.Dataset) -> View | None:
    position = str(header.get("ViewPosition", "") or "").strip().upper()
    if position:
        return VIEW_POSITIONS.get(position)
    codes = header.get("ViewCodeSequence") or []
    return VIEW_CODES.get(str(codes[0].get("CodeValue", "")).strip()) if len(codes) else None


def _text(header: pydicom.Dataset, tag: str) -> str:
    value = header.get(tag)
    return " ".join(str(value).replace("^", " ").split())[:200] if value is not None else ""


def _date(header: pydicom.Dataset, tag: str) -> str:
    """20100718 -> 2010-07-18; "" when it is not a date."""
    value = _text(header, tag)
    return f"{value[:4]}-{value[4:6]}-{value[6:8]}" if len(value) == 8 and value.isdigit() else ""


def _patient(header: pydicom.Dataset) -> PatientDetails | None:
    found = PatientDetails(name=_text(header, "PatientName"), number=_text(header, "PatientID"),
                           birth_date=_date(header, "PatientBirthDate"), study_date=_date(header, "StudyDate"),
                           accession_number=_text(header, "AccessionNumber"),
                           study_uid=_text(header, "StudyInstanceUID"))
    return found if found.known else None


class MammoFmDecoder:
    def decode(self, name: str, data: bytes) -> Mammogram:
        if _is_dicom(name, data):
            return self._decode_dicom(name, data)
        return self._decode_picture(name, data)

    def _decode_dicom(self, name: str, data: bytes) -> Mammogram:
        try:
            header = pydicom.dcmread(io.BytesIO(data), stop_before_pixels=True, force=True)
            damaged = not compressed.is_consistent(pydicom.dcmread(io.BytesIO(data), force=True))
        except Exception as exc:
            raise UnreadableImage("Fichier DICOM illisible.") from exc
        warnings = _check_exam_type(header)
        if str(header.get("PresentationIntentType", "")).upper() == "FOR PROCESSING":
            raise UnreadableImage("Image « For Processing » (brute) : utilisez l'image « For Presentation ».")
        if damaged:
            raise UnreadableImage("Fichier DICOM abîmé : exportez-le à nouveau.")
        import mammofm  # heavy import, kept local to this adapter

        try:
            # Not NamedTemporaryFile: Windows does not let Mammo-FM open a file that we still hold open.
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "image.dcm"
                path.write_bytes(data)
                image = mammofm.preprocess(str(path))
        except Exception as exc:
            raise UnreadableImage("Impossible de lire l'image contenue dans ce fichier DICOM.") from exc
        side = str(header.get("ImageLaterality", "") or "").upper()
        return Mammogram(
            name=name,
            pixels=np.asarray(image.convert("L").resize(INPUT_SIZE, Image.BILINEAR), dtype=np.uint8),
            source_format=SourceFormat.DICOM,
            laterality=Laterality(side) if side in ("L", "R") else None,
            view=_view(header),
            warnings=warnings,
            patient=_patient(header),
        )

    def _decode_picture(self, name: str, data: bytes) -> Mammogram:
        try:
            picture = Image.open(io.BytesIO(data))
            picture.load()
        except (UnidentifiedImageError, OSError) as exc:
            raise UnreadableImage(
                "Ni un fichier DICOM ni une image lisible. Enregistrez les photos en JPEG ou PNG.") from exc
        picture = ImageOps.exif_transpose(picture)
        if picture.mode.startswith(("I", "F")):  # 16-bit exports: Pillow's convert("L") would turn them all white
            values = np.asarray(picture, dtype=np.float32)
            picture = Image.fromarray(((values - values.min()) / (np.ptp(values) or 1) * 255).astype(np.uint8))
        gray = np.asarray(picture.convert("L"), dtype=np.float32)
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
