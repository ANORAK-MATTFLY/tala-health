"""The log of a packaged server, which has no console."""
from __future__ import annotations

import contextlib
import sys
from pathlib import Path

MAX_LOG_BYTES = 5 * 1024 * 1024


def log_to(path: Path) -> None:
    """Everything printed or logged goes to this file."""
    sys.stdout = sys.stderr = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115  (open until exit)


def tail(log: Path | None, characters: int) -> str:
    """Its end: the latest lines, whole. "" when there is none."""
    try:
        with open(log, "rb") as file:  # type: ignore[arg-type]
            file.seek(0, 2)
            file.seek(max(0, file.tell() - characters))
            text = file.read().decode("utf-8", errors="replace")
    except (OSError, TypeError):
        return ""
    text = text[-characters:]
    return text if len(text) < characters else text[text.find("\n") + 1:]


def shorten(log: Path) -> None:
    with contextlib.suppress(OSError):  # none yet, or another copy of the program has it open (Windows)
        if log.stat().st_size > MAX_LOG_BYTES:
            log.replace(log.with_suffix(".old.log"))
