"""Check a packaged server as the desktop app uses it: start it, create the account, analyse a mammogram and a chest CT scan, stop it.

    python packaging/smoke_test.py <tala-server executable>

The DICOMs are synthetic, so this checks that everything needed is in the package, not the quality of the model.
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pydicom
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import (
    CTImageStorage,
    DigitalMammographyXRayImageStorageForPresentation,
    ExplicitVRLittleEndian,
    generate_uid,
)

START_TIMEOUT = 300
# Must never be found in clear in the database: the history encrypts them (backend/src/tala/exams/protection.py).
PATIENT_NAME, PATIENT_NUMBER = "ESSAI^Patiente", "SMOKE-4242"
# The server watches its parent, so it is started by a process that we can kill, like the app.
LAUNCHER = """
import os, subprocess, sys
subprocess.Popen([*sys.argv[1:], "--parent-pid", str(os.getpid())])
sys.stdin.read()
"""


def synthetic_mammogram() -> bytes:
    rows, cols = 1600, 1200
    y, x = np.mgrid[:rows, :cols]
    inside = (x / 800) ** 2 + ((y - rows / 2) / 700) ** 2 < 1
    pixels = np.where(inside, 1500 + np.random.default_rng(0).normal(0, 200, (rows, cols)), 0).clip(0, 4095)
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = DigitalMammographyXRayImageStorageForPresentation
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = FileDataset("", {}, file_meta=meta, preamble=b"\0" * 128)
    ds.SOPClassUID, ds.SOPInstanceUID = meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID
    ds.Modality, ds.PresentationIntentType = "MG", "FOR PRESENTATION"
    ds.ImageLaterality, ds.ViewPosition = "L", "CC"
    ds.PatientName, ds.PatientID = PATIENT_NAME, PATIENT_NUMBER
    ds.PhotometricInterpretation, ds.SamplesPerPixel = "MONOCHROME2", 1
    ds.Rows, ds.Columns = rows, cols
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 12, 11, 0
    ds.PixelData = pixels.astype("<u2").tobytes()
    out = io.BytesIO()
    pydicom.dcmwrite(out, ds)
    return out.getvalue()


def synthetic_ct() -> list[bytes]:
    """200 slices of 512 x 512, the size of a real scan: its time and memory are those of a hospital's."""
    size, slices, series = 512, 200, generate_uid()
    y, x = np.mgrid[:size, :size] - size / 2
    body = (x / 220) ** 2 + (y / 160) ** 2 < 1
    lungs = ((abs(x) - 100) / 70) ** 2 + (y / 110) ** 2 < 1
    pixels = np.where(lungs, 200, np.where(body, 1050, 24)).astype("<u2").tobytes()
    files = []
    for n in range(slices):
        meta = FileMetaDataset()
        meta.MediaStorageSOPClassUID, meta.MediaStorageSOPInstanceUID = CTImageStorage, generate_uid()
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds = FileDataset("", {}, file_meta=meta, preamble=b"\0" * 128)
        ds.SOPClassUID, ds.SOPInstanceUID, ds.SeriesInstanceUID = CTImageStorage, meta.MediaStorageSOPInstanceUID, series
        ds.Modality, ds.BodyPartExamined = "CT", "CHEST"
        ds.PatientName, ds.PatientID = PATIENT_NAME, PATIENT_NUMBER
        ds.ImagePositionPatient, ds.ImageOrientationPatient = [0, 0, n * 1.5], [1, 0, 0, 0, 1, 0]
        ds.PixelSpacing, ds.SliceThickness = [0.7, 0.7], 1.5
        ds.RescaleIntercept, ds.RescaleSlope = -1024, 1
        ds.PhotometricInterpretation, ds.SamplesPerPixel = "MONOCHROME2", 1
        ds.Rows, ds.Columns = size, size
        ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 16, 15, 0
        ds.PixelData = pixels
        out = io.BytesIO()
        pydicom.dcmwrite(out, ds)
        files.append(out.getvalue())
    return files


def compress(dicom: bytes, syntax: int) -> bytes:
    """As hospital archives often store them: checks that the package has what reads them."""
    import gdcm

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        plain, compressed = Path(tmp) / "plain.dcm", Path(tmp) / "compressed.dcm"
        plain.write_bytes(dicom)
        reader, change, writer = gdcm.ImageReader(), gdcm.ImageChangeTransferSyntax(), gdcm.ImageWriter()
        reader.SetFileName(str(plain))
        assert reader.Read()
        change.SetTransferSyntax(gdcm.TransferSyntax(syntax))
        change.SetInput(reader.GetImage())
        assert change.Change()
        writer.SetFile(reader.GetFile())
        writer.SetFileName(str(compressed))
        writer.SetImage(change.GetOutput())
        assert writer.Write()
        return compressed.read_bytes()


def post(url: str, body: bytes, content_type: str, token: str = "") -> dict:
    headers = {"Content-Type": content_type, **({"Authorization": f"Bearer {token}"} if token else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=960) as res:
            return json.load(res)
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"{url}: {exc.code} {exc.read().decode()}") from exc


def get(url: str, token: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"}), timeout=60) as res:
        return json.load(res)


def send(url: str, token: str, dicoms: list[bytes]) -> dict:
    boundary = "tala-smoke-test"
    body = b"".join((f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{n}.dcm"\r\n'
                     "Content-Type: application/octet-stream\r\n\r\n").encode() + dicom + b"\r\n"
                    for n, dicom in enumerate(dicoms))
    return post(url, body + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}", token)


def analyse_ct(url: str, token: str) -> list[float]:
    scan = synthetic_ct()
    started = time.time()
    answer = send(f"{url}/api/chest/analyses", token, scan)
    risks = [year["risk"] for year in answer["risks"]]
    assert not answer["problems"] and len(risks) == 6 and all(0 <= risk <= 1 for risk in risks), answer
    print(f"Analysed a chest CT scan in {time.time() - started:.0f} s")
    if sys.platform == "win32":  # what a hospital's computer needs
        subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Process tala-server | ForEach-Object "
                        "{ 'Most memory used by a process: {0:N1} GB' -f ($_.PeakWorkingSet64 / 1GB) }"], check=False)
    return risks


def analyse(url: str, token: str, dicom: bytes) -> float:
    started = time.time()
    answer = send(f"{url}/api/breast/analyses", token, [dicom])
    assert not answer["problems"], answer["problems"]
    assert answer["saved"] is True, "not kept in the history: is its key readable on this system?"
    assert answer["patient"]["number"] == PATIENT_NUMBER
    assert 0 <= answer["results"][0]["cancer"] <= 1
    print(f"Analysed one image in {time.time() - started:.1f} s")
    return answer["results"][0]["cancer"]


def is_up(url: str) -> bool:
    try:
        urllib.request.urlopen(f"{url}/api/health", timeout=5).close()
        return True
    except OSError:
        return False


def check(server: Path, folder: Path, account_exists: bool = False) -> tuple[float, list[float]]:
    ready_file, log = folder / "ready.json", folder / "data" / "server.log"
    started = time.time()
    app = subprocess.Popen([sys.executable, "-c", LAUNCHER, str(server), "--ready-file", str(ready_file),
                            "--data-dir", str(folder / "data")], stdin=subprocess.PIPE)
    try:
        while not ready_file.exists():
            if time.time() - started > START_TIMEOUT:
                raise SystemExit(f"Not ready after {START_TIMEOUT} s")
            time.sleep(0.2)
        ready = json.loads(ready_file.read_text())
        url = ready["url"]
        print(f"Ready in {time.time() - started:.1f} s at {url}")
        assert ready["setup_needed"] is not account_exists

        account = json.dumps({"name": "Hôpital d'essai", "password": "4826"}).encode()
        action = "login" if account_exists else "register"
        token = post(f"{url}/api/auth/{action}", account, "application/json")["token"]
        import gdcm

        dicom = synthetic_mammogram()
        score = analyse(url, token, dicom)
        for syntax in (gdcm.TransferSyntax.JPEGLosslessProcess14_1, gdcm.TransferSyntax.JPEGLSLossless):
            assert analyse(url, token, compress(dicom, syntax)) == score, "a compressed DICOM gives another result"
        found = get(f"{url}/api/breast/exams?q=4242", token)["exams"]
        risks = analyse_ct(url, token)
        assert len(found) >= 3 and found[0]["patient"]["name"] == "ESSAI Patiente", found
    except BaseException:
        if log.exists():
            print(log.read_text(encoding="utf-8", errors="replace")[-8000:], file=sys.stderr)
        raise
    finally:
        app.kill()
        app.wait()
    deadline = time.time() + 15
    while is_up(url):
        if time.time() > deadline:
            raise SystemExit("The server is still running after the app was killed")
        time.sleep(0.5)
    print("Stopped with the app")
    clear = [b for b in (PATIENT_NUMBER.encode(), b"ESSAI") if any(b in f.read_bytes() for f in (folder / "data").glob("*.sqlite3*"))]
    assert not clear, f"found in clear in the database: {clear}"
    print("History kept, and encrypted")
    return score, risks


def check_without_model(server: Path, folder: Path, expected: tuple[float, list[float]]) -> None:
    """As after an update of the app alone: the models of the data folder are used."""
    inside = [server.parent / "_internal" / name for name in ("model", "artifacts/weights")]
    aside = [server.parent / f"aside-{n}" for n in range(len(inside))]
    for origin, target in zip(inside, aside, strict=True):
        origin.rename(target)
    try:
        assert check(server, folder, account_exists=True) == expected, "another result without the models in the app"
    finally:
        for origin, target in zip(inside, aside, strict=True):
            target.rename(origin)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    # ignore_cleanup_errors: Windows may still hold the log for an instant after the server ends.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        program = Path(sys.argv[1]).resolve()
        results = check(program, Path(tmp))
        (Path(tmp) / "ready.json").unlink()
        check_without_model(program, Path(tmp), results)
