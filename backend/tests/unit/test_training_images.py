import base64
import io
from pathlib import Path

import cv2
import numpy as np
import pydicom
import pytest
from PIL import Image
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian

from tala.breast.domain.errors import UnreadableImage
from tala.breast.domain.model import Laterality, Mammogram, SourceFormat, View, ViewLabel
from tala.breast.infrastructure.decoders import MammoFmDecoder
from tala.breast.infrastructure.training_images import keep_breast_only, prepare

SAMPLES = Path(__file__).resolve().parents[3] / "samples" / "mammograms"


def mammogram(text_at=(520, 120)):
    """A breast against the left side, and a name written beside it."""
    pixels = np.zeros((1520, 912), np.uint8)
    cv2.ellipse(pixels, (0, 760), (430, 620), 0, -90, 90, 140, -1)
    if text_at:
        cv2.putText(pixels, "MARIE K 1971", text_at, cv2.FONT_HERSHEY_SIMPLEX, 1.6, 255, 4)
    return pixels


def test_text_beside_the_breast_disappears_and_the_breast_does_not():
    pixels = mammogram()
    kept = keep_breast_only(pixels)
    assert not kept[:, 460:].any()
    breast = mammogram(text_at=None) > 0
    assert (kept[breast] == pixels[breast]).mean() > 0.99


def test_text_that_touches_the_breast_is_cut_beside_it():
    kept = keep_breast_only(mammogram(text_at=(400, 760)))
    assert not kept[:, 480:].any()


@pytest.mark.parametrize("file", sorted(SAMPLES.rglob("*.dcm")), ids=lambda f: f"{f.parent.name}/{f.stem}")
def test_real_breasts_are_kept_whole(file):
    pixels = MammoFmDecoder().decode(file.name, file.read_bytes()).pixels
    lost = (pixels > 0) & (keep_breast_only(pixels) == 0)
    assert lost.sum() < 0.005 * (pixels > 0).sum()
    assert pixels[lost].max(initial=0) < 10


def test_an_empty_image_is_refused():
    with pytest.raises(UnreadableImage):
        keep_breast_only(np.zeros((1520, 912), np.uint8))


class Decoder:
    def decode(self, name, data):
        if name == "bad":
            raise UnreadableImage("illisible")
        source = SourceFormat.PICTURE if name == "photo" else SourceFormat.DICOM
        labelled = name != "unnamed"
        return Mammogram(name, mammogram(), source, Laterality.RIGHT if labelled else None,
                         View.CC if labelled else None)


def dicom(burned_in="NO"):
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.PatientName, ds.BurnedInAnnotation = "Marie", burned_in
    file = io.BytesIO()
    pydicom.dcmwrite(file, ds)
    return file.getvalue()


def test_only_dicoms_without_written_details_are_prepared():
    uploads = [("a", dicom()), ("photo", b""), ("bad", b""), ("b", dicom("YES")), ("unnamed", dicom()),
               ("unnamed", dicom())]
    prepared = prepare(Decoder(), uploads, {5: ViewLabel(Laterality.LEFT, View.MLO)})
    assert [(p["side"], p["view"]) for p in prepared] == [("R", "CC"), ("L", "MLO")]
    png = base64.b64decode(prepared[0]["png"])
    assert b"Marie" not in png
    # Nothing but pixels: TALA Central refuses any other part (central/src/lib/png.ts).
    assert {png[i:i + 4] for i in _parts(png)} == {b"IHDR", b"IDAT", b"IEND"}
    assert Image.open(io.BytesIO(png)).mode == "L"


def _parts(png):
    at = 8
    while at < len(png):
        yield at + 4
        at += 12 + int.from_bytes(png[at:at + 4], "big")
