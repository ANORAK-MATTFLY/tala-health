"""The log of a packaged server, which has no console."""
from __future__ import annotations

import contextlib
import sys
from pathlib import Path

MAX_LOG_BYTES = 5 * 1024 * 1024


def log_to(path: Path) -> None:
    """Everything printed or logged goes to this file."""
    sys.stdout = sys.stderr = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115  (open until exit)


def shorten(log: Path) -> None:
    with contextlib.suppress(OSError):  # none yet, or another copy of the program has it open (Windows)
        if log.stat().st_size > MAX_LOG_BYTES:
            log.replace(log.with_suffix(".old.log"))
