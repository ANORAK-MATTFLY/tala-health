"""Made-up chest CT scans, and a model that needs no weights."""
from __future__ import annotations

import io

import numpy as np
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian

from tala.chest.domain.model import ChestScan, LungCancerRisk, Patient, Slice


def ct_slice(n: int = 0, **changes) -> Slice:
    values = {"name": f"{n}.dcm", "uid": f"1.{n}", "series": "1", "position": n * 2.0, "pixel_spacing": (0.7, 0.7),
              "thickness": 2.0, "pixels": np.zeros((4, 4), np.float32), "patient": Patient("Mbuyi", "12")}
    return Slice(**{**values, **changes})


def ct_slices(count: int = 100) -> list[Slice]:
    return [ct_slice(n) for n in range(count)]


def dicom(n: int = 0, value: int = 0, thickness: float = 5, **changes) -> bytes:
    ds = Dataset()
    ds.file_meta = FileMetaDataset()
    ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.file_meta.MediaStorageSOPClassUID = ds.SOPClassUID = CTImageStorage
    ds.file_meta.MediaStorageSOPInstanceUID = ds.SOPInstanceUID = f"1.2.3.{n + 1}"
    ds.SeriesInstanceUID = "1.2.3"
    ds.Modality, ds.BodyPartExamined = "CT", "CHEST"
    ds.PatientName, ds.PatientID, ds.PatientBirthDate, ds.StudyDate = "MBUYI^Espérance", "12", "19600302", "20261224"
    ds.SpecificCharacterSet = "ISO_IR 192"
    ds.ImagePositionPatient, ds.ImageOrientationPatient = [0, 0, n * thickness], [1, 0, 0, 0, 1, 0]
    ds.PixelSpacing, ds.SliceThickness = [0.7, 0.7], thickness
    ds.RescaleIntercept, ds.RescaleSlope = -1024, 1
    ds.Rows = ds.Columns = 32
    ds.BitsAllocated = ds.BitsStored = 16
    ds.HighBit, ds.PixelRepresentation, ds.SamplesPerPixel = 15, 0, 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.PixelData = np.full((32, 32), value + 1024, np.uint16).tobytes()
    for name, changed in changes.items():
        setattr(ds, name, changed)
    file = io.BytesIO()
    ds.save_as(file, enforce_file_format=True)
    return file.getvalue()


class FakeRiskModel:
    model_name = "fake"
    population = "personne"

    def assess(self, scan: ChestScan) -> LungCancerRisk:
        return LungCancerRisk((0.01, 0.02, 0.03, 0.04, 0.05, 0.06))
