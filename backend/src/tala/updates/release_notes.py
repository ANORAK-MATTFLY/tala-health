"""The release notes of each version, in French: client/assets/release_notes/<version>.md, written with the
release-notes skill. The app shows them, and so does the menu of the hospital server, which carries them in its package.
"""
from __future__ import annotations

import re
from pathlib import Path

from tala.shared.config import REPO_ROOT

FOLDER = REPO_ROOT / "client" / "assets" / "release_notes"
MAX_CHARACTERS = 20_000  # far more than a page: what a signed file can carry
VERSION = re.compile(r"\d+\.\d+\.\d+")


def versions(folder: Path = FOLDER) -> list[str]:
    """Those whose notes are here, the newest first."""
    found = [f.stem for f in folder.glob("*.md") if VERSION.fullmatch(f.stem)]
    return sorted(found, key=lambda v: tuple(map(int, v.split("."))), reverse=True)


def read(version: str, folder: Path = FOLDER) -> str:
    """"" when there are none."""
    file = folder / f"{version}.md"
    return file.read_text(encoding="utf-8") if VERSION.fullmatch(version) and file.is_file() else ""


def as_text(notes: str) -> str:
    """For a terminal: without the marks of Markdown."""
    lines = []
    for line in notes.splitlines():
        line = line.replace("**", "").replace("`", "")
        if line.startswith("## "):
            lines += ["", line[3:].upper()]
        elif line.startswith("# "):
            lines.append(line[2:])
        elif re.fullmatch(r"\*[^*]+\*", line.strip()):
            lines.append(line.strip()[1:-1])
        elif line.startswith("- "):
            lines.append(f"  • {line[2:]}")
        elif re.match(r"\d+\. ", line):
            lines.append(f"  {line}")
        elif line.strip():
            lines += ["", line] if lines and lines[-1].startswith("  ") else [line]  # after a list
    return "\n".join(lines).strip()
