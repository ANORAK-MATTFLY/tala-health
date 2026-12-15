import io

import numpy as np
import pydicom
import pytest
from PIL import Image
from pydicom.uid import ExplicitVRLittleEndian

from tala.breast.domain.errors import UnreadableImage
from tala.breast.domain.model import Laterality, View
from tala.breast.infrastructure.decoders import MammoFmDecoder


def breast_pixels() -> np.ndarray:
    """A bright half-disc against the left edge of a dark film."""
    y, x = np.mgrid[:900, :600]
    inside = ((y - 450) / 380) ** 2 + (x / 420) ** 2 < 1
    return np.where(inside, 1500 + 600 * np.sin(x / 23) * np.cos(y / 31), 0).astype(np.uint16)


def dicom(**tags) -> bytes:
    ds = pydicom.Dataset()
    ds.SOPClassUID, ds.SOPInstanceUID = "1.2.840.10008.5.1.4.1.1.1.2", pydicom.uid.generate_uid()
    pixels = breast_pixels()
    ds.Rows, ds.Columns = pixels.shape
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation, ds.SamplesPerPixel = 16, 12, 11, 0, 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.Modality, ds.ImageLaterality, ds.ViewPosition = "MG", "L", "CC"
    ds.PixelData = pixels.tobytes()
    for name, value in tags.items():
        setattr(ds, name, value)
    ds.file_meta = pydicom.dataset.FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.file_meta.MediaStorageSOPClassUID, ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPClassUID, ds.SOPInstanceUID
    buffer = io.BytesIO()
    ds.save_as(buffer, enforce_file_format=True)
    return buffer.getvalue()


def png(array: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(array).save(buffer, "PNG")
    return buffer.getvalue()


def test_reads_a_mammogram_and_what_it_shows():
    m = MammoFmDecoder().decode("a.dcm", dicom())
    assert (m.laterality, m.view, m.warnings) == (Laterality.LEFT, View.CC, ())


@pytest.mark.parametrize(("tags", "reason"), [
    ({"Modality": "CT"}, "scanner"),
    ({"Modality": "US", "BodyPartExamined": "BREAST"}, "échographie"),
    ({"Modality": "XA"}, "XA"),
    ({"Modality": "CR", "BodyPartExamined": "CHEST"}, "CHEST"),
])
def test_refuses_other_exams(tags, reason):
    with pytest.raises(UnreadableImage, match=reason):
        MammoFmDecoder().decode("a.dcm", dicom(**tags))


@pytest.mark.parametrize("tags", [
    {"Modality": ""}, {"Modality": "CR"}, {"Modality": "OT", "BodyPartExamined": "BREAST"},
])
def test_accepts_but_warns_when_the_label_is_vague(tags):
    [warning] = MammoFmDecoder().decode("a.dcm", dicom(**tags)).warnings
    assert "n'indique pas" in warning


def test_a_16_bit_png_keeps_its_detail():
    deep = MammoFmDecoder().decode("a.png", png(breast_pixels() * 16)).pixels
    plain = MammoFmDecoder().decode("a.png", png((breast_pixels() / 2100 * 255).astype(np.uint8))).pixels
    assert deep.std() > 20
    assert np.abs(deep.astype(int) - plain.astype(int)).mean() < 3


def view_code(value: str) -> pydicom.Sequence:
    code = pydicom.Dataset()
    code.CodeValue, code.CodingSchemeDesignator, code.CodeMeaning = value, "SCT", "view"
    return pydicom.Sequence([code])


@pytest.mark.parametrize(("tags", "view"), [
    ({"ViewPosition": "", "ViewCodeSequence": view_code("399162004")}, View.CC),
    ({"ViewPosition": "", "ViewCodeSequence": view_code("R-10226")}, View.MLO),
    ({"ViewPosition": "ML"}, View.MLO),
    ({"ViewPosition": "", "ViewCodeSequence": view_code("999")}, None),
    ({"ViewPosition": "", "ViewCodeSequence": pydicom.Sequence([])}, None),
    ({"ViewPosition": ""}, None),
])
def test_reads_the_view_from_either_field(tags, view):
    assert MammoFmDecoder().decode("a.dcm", dicom(**tags)).view is view
