"""What a release is made of, signed by the TALA team on a computer of its own (packaging/sign_release.py).

"TALAU1.<content>.<signature>", in base64url. Every computer checks it, whatever brought it: TALA Central, the hospital
server or a USB stick. None of them is trusted.
"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass

PREFIX = "TALAU1"
# The app's installers, and the hospital server's.
SYSTEMS = ("windows", "macos", "server")
MAX_BYTES = 4 * 1024**3


class NotAnUpdate(Exception):
    pass


@dataclass(frozen=True)
class File:
    name: str
    size: int
    sha256: str
    url: str  # empty: only on a USB stick


@dataclass(frozen=True)
class Manifest:
    version: str
    notes: str
    files: dict[str, File]  # by system


def read(text: str, public_key: str) -> Manifest:
    """Raises NotAnUpdate unless it was signed with our key."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        prefix, content, signature = text.strip().split(".")
        if prefix != PREFIX or not public_key:
            raise NotAnUpdate
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key)).verify(
            _decode(signature), f"{prefix}.{content}".encode())
        fields = json.loads(_decode(content))
        files = {system: _file(value) for system, value in fields["files"].items() if system in SYSTEMS}
        if not re.fullmatch(r"\d+\.\d+\.\d+", fields["version"]) or not files:
            raise NotAnUpdate
        return Manifest(fields["version"], str(fields["notes"]), files)
    except (ValueError, KeyError, TypeError, AttributeError, InvalidSignature) as exc:
        raise NotAnUpdate from exc


def _file(value: dict) -> File:
    file = File(value["name"], value["size"], value["sha256"], value.get("url", ""))
    # Signed, but a mistake must not write anywhere else than in our folder, nor fill the disk.
    if not (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", file.name) and re.fullmatch(r"[0-9a-f]{64}", file.sha256)
            and isinstance(file.size, int) and 0 < file.size <= MAX_BYTES
            and (not file.url or file.url.startswith("https://"))):
        raise NotAnUpdate
    return file


def numbers(version: str) -> tuple[int, ...]:
    return tuple(int(part) if part.isdigit() else 0 for part in version.split("."))


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
