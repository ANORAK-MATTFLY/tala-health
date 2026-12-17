"""What a compressed image says of itself, compared with what its DICOM file says.

GDCM, which decodes JPEG Lossless and JPEG-LS, ends the whole program when the sizes differ, instead of raising an
error. This catches nearly every damaged file; a few may still stop the engine, which the app then offers to restart.
"""
from __future__ import annotations

import pydicom
from pydicom.encaps import generate_frames

# JPEG (baseline, extended, lossless) and JPEG-LS; then JPEG 2000.
JPEG = {f"1.2.840.10008.1.2.4.{n}" for n in (50, 51, 57, 70, 80, 81)}
JPEG_2000 = {f"1.2.840.10008.1.2.4.{n}" for n in (90, 91)}
# "Start of frame" markers: the part that holds the size. F7 is JPEG-LS.
FRAME = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF, 0xF7}


def is_consistent(dataset: pydicom.Dataset) -> bool:
    """False when the file is damaged. True for what is not one of these formats: other code reads it."""
    syntax = dataset.file_meta.get("TransferSyntaxUID")
    if syntax not in JPEG | JPEG_2000:
        return True
    try:
        data = next(generate_frames(dataset.PixelData, number_of_frames=1))
        height, width, samples, bits = _jpeg(data) if syntax in JPEG else _jpeg_2000(data)
    except (ValueError, IndexError, StopIteration, AttributeError):
        return False
    expected = dataset.get("Rows"), dataset.get("Columns"), dataset.get("SamplesPerPixel", 1)
    return (height, width, samples) == expected and bits <= dataset.get("BitsAllocated", 0)


def _jpeg(data: bytes) -> tuple[int, int, int, int]:
    """Height, width, samples per pixel and bits of each."""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    at = 2
    while True:
        if data[at] != 0xFF:
            raise ValueError("damaged")
        marker = data[at + 1]
        if marker == 0xFF:  # filling
            at += 1
            continue
        if marker in FRAME:
            return _number(data, at + 5), _number(data, at + 7), data[at + 9], data[at + 4]
        if marker == 0xDA:  # the image itself: no size was found
            raise ValueError("damaged")
        at += 2 + _number(data, at + 2)


def _jpeg_2000(data: bytes) -> tuple[int, int, int, int]:
    at = data.index(b"\xff\x4f\xff\x51") + 8  # also inside a JP2 file, which some makers wrongly use
    right, bottom, left, top = (_number(data, at + 4 * i, 4) for i in range(4))
    return bottom - top, right - left, _number(data, at + 32), (data[at + 34] & 0x7F) + 1


def _number(data: bytes, at: int, size: int = 2) -> int:
    if at + size > len(data):
        raise IndexError
    return int.from_bytes(data[at:at + size], "big")
