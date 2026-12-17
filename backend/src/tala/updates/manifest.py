"""What a release is made of, signed by the TALA team on a computer of its own (packaging/sign_release.py).

The app and the model have separate versions, and separate signed files, in base64url: "TALAU1.<content>.<signature>"
for the app, "TALAM1.<content>.<signature>" for a model.

Every computer checks it, whatever brought it: TALA Central, the hospital
server or a USB stick. None of them is trusted.
"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Kind:
    name: str
    prefix: str
    systems: tuple[str, ...]  # what there may be a file for


# "windows" and "macos" contain a model, for a computer that has none; "windows-app" and "macos-app" do not.
APP = Kind("app", "TALAU1", ("windows", "macos", "server", "windows-app", "macos-app"))
MODEL = Kind("model", "TALAM1", ("model",))
KINDS = (APP, MODEL)
MAX_BYTES = 4 * 1024**3
MAX_NOTES = 20_000  # characters of release notes


class NotAnUpdate(Exception):
    pass


@dataclass(frozen=True)
class File:
    name: str
    size: int
    sha256: str
    url: str  # empty: only on a USB stick


@dataclass(frozen=True)
class Evaluation:
    """What the administrator of the hospital sees before allowing a model."""

    sensitivity: float
    specificity: float
    breasts: int
    patients: str  # who they were, in French
    african_patients: bool


@dataclass(frozen=True)
class Manifest:
    version: str
    notes: str
    files: dict[str, File]  # by system
    kind: Kind = APP
    model_format: int = 0  # of the model, or of the ones that this app can use; 0 when not said
    evaluation: Evaluation | None = None  # always there for a model
    release_notes: str = ""  # the full notes of an app, in French: what to read before allowing it

    @property
    def folder(self) -> str:
        """Where its files are kept."""
        return self.version if self.kind is APP else f"{self.kind.name}-{self.version}"


def kind_of(system: str) -> Kind:
    return MODEL if system in MODEL.systems else APP


def read(text: str, public_key: str) -> Manifest:
    """Raises NotAnUpdate unless it was signed with our key."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        prefix, content, signature = text.strip().split(".")
        kind = next((k for k in KINDS if k.prefix == prefix), None)
        if kind is None or not public_key:
            raise NotAnUpdate
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key)).verify(
            _decode(signature), f"{prefix}.{content}".encode())
        fields = json.loads(_decode(content))
        files = {system: _file(value) for system, value in fields["files"].items() if system in kind.systems}
        if not re.fullmatch(r"\d+\.\d+\.\d+", fields["version"]) or not files:
            raise NotAnUpdate
        release_notes = fields.get("release_notes", "")  # versions signed before it was carried have none
        if not isinstance(release_notes, str) or len(release_notes) > MAX_NOTES:
            raise NotAnUpdate
        return Manifest(fields["version"], str(fields["notes"]), files, kind, int(fields.get("model_format", 0)),
                        _evaluation(fields["evaluation"]) if kind is MODEL else None, release_notes)
    except (ValueError, KeyError, TypeError, AttributeError, InvalidSignature) as exc:
        raise NotAnUpdate from exc


def _evaluation(value: dict) -> Evaluation:
    read = Evaluation(float(value["sensitivity"]), float(value["specificity"]), int(value["breasts"]),
                      str(value["patients"]), value["african_patients"] is True)
    if not (0 <= read.sensitivity <= 1 and 0 <= read.specificity <= 1 and read.breasts > 0 and read.patients):
        raise NotAnUpdate
    return read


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
