"""Images as Sybil was trained to see them. Expected values: torchio 0.18.74, the version its authors used."""
import numpy as np
import pytest
import torch

from tala.chest.domain.errors import UnreadableSlice
from tala.chest.domain.model import ChestScan
from tala.chest.infrastructure.dicom import DicomSliceReader, prepare
from tala.chest.infrastructure.volume import SIZE, fit, resample, volume
from tests.chest import ct_slice, dicom


@pytest.mark.parametrize(("slices", "thickness", "expected"), [
    (194, 2.0, 156),  # Sybil's example scan: later versions of torchio make 155
    (125, 1.2, 61), (250, 0.6, 61), (100, 2.5, 100), (300, 1.0, 120), (200, 1.25, 100), (150, 0.8, 49), (200, 0.7, 56),
])
def test_number_of_slices_after_resampling(slices, thickness, expected):
    rounded = torch.tensor(thickness).item()
    assert resample(torch.zeros(1, 1, slices).double(), 2, rounded, 2.5).shape[2] == expected


def test_values_are_read_between_two_slices():
    line = torch.arange(6).double().view(1, 1, 6)
    assert resample(line, 2, 1.0, 2.0).flatten().tolist() == [0.5, 2.5, 4.5]
    assert resample(line, 2, 1.0, 4.0).flatten().tolist() == [1.5, 0.0]  # the second is outside


def test_cuts_or_fills_both_sides():
    line = torch.arange(1, 6).view(1, 1, 5)
    assert fit(line, 2, 8).flatten().tolist() == [0, 0, 1, 2, 3, 4, 5, 0]
    assert fit(line, 2, 2).flatten().tolist() == [3, 4]
    assert fit(line, 2, 5).equal(line)


def test_every_scan_gets_the_same_size():
    slices = [ct_slice(n, position=n * 5.0, thickness=5.0, pixels=np.ones((256, 256), np.float32)) for n in range(40)]
    x = volume(ChestScan.from_slices(slices))
    assert x.shape == (1, 3, SIZE[2], SIZE[0], SIZE[1])
    assert x[0, 0].equal(x[0, 2])
    assert x.sum(dim=(0, 1, 3, 4)).count_nonzero() == 80  # 200 mm


def test_shows_the_densities_of_the_lungs():
    shown = [round(float(prepare(np.full((32, 32), hu))[0, 0]), 4) for hu in (-3000, -600, 3000)]
    assert shown == [round((grey - 128.1722) / 87.1849, 4) for grey in (0, 128, 255)]


def test_reads_a_slice():
    s = DicomSliceReader().read("a.dcm", dicom(3, value=-600))
    assert (s.position, s.thickness, s.pixel_spacing, s.pixels.shape) == (15, 5, (0.7, 0.7), (256, 256))
    assert (s.patient.name, s.patient.birth_date, s.patient.study_date) == ("MBUYI Espérance", "1960-03-02",
                                                                            "2026-12-24")
    assert (s.body_part, s.contrast) == ("CHEST", False)


@pytest.mark.parametrize(("data", "reason"), [
    (b"x", "DICOM lisible"),
    (dicom(Modality="MG"), "pas une image de scanner"),
    (dicom(ImageOrientationPatient=[1, 0, 0, 0, 0, -1]), "coupe horizontale"),
    (dicom(SliceThickness=None), "épaisseur"),
    (dicom(NumberOfFrames=2), "plusieurs coupes"),
    (dicom(PixelData=b"xx"), "Impossible de lire"),
])
def test_refuses_other_files(data, reason):
    with pytest.raises(UnreadableSlice, match=reason):
        DicomSliceReader().read("a", data)
