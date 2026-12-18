"""What TALA Central learns about this computer, so that the team sees one that is slow or out of date (#37).

Never the name of a person: the identifier is made at random, once, and kept in the data folder.
"""
from __future__ import annotations

import ctypes
import os
import platform
import statistics
import sys
import uuid
from pathlib import Path

from tala.shared.config import version

ID_FILE = "computer.id"


def identifier(folder: Path) -> str:
    file = folder / ID_FILE
    if file.is_file():
        known = file.read_text(encoding="ascii").strip()
        if len(known) == 32 and known.isalnum():
            return known
    made = uuid.uuid4().hex
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(made, encoding="ascii")
    return made


def memory_gb() -> float | None:
    """Of the whole computer; None when it cannot be known."""
    try:
        if sys.platform == "win32":
            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("available", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                            ("page_available", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                            ("virtual_available", ctypes.c_ulonglong), ("extended", ctypes.c_ulonglong)]

            status = Status(length=ctypes.sizeof(Status))
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):  # type: ignore[attr-defined]
                return None
            total = status.total
        else:
            total = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (AttributeError, OSError, ValueError):
        return None
    return round(total / 1024**3, 1)


def facts(folder: Path, recent_seconds: list[float]) -> dict:
    """`recent_seconds`: how long its last analyses took."""
    return {
        "computer": identifier(folder),
        "version": version(),
        "system": platform.platform()[:100],
        "memory_gb": memory_gb(),
        "seconds": round(statistics.median(recent_seconds), 1) if recent_seconds else None,
    }
