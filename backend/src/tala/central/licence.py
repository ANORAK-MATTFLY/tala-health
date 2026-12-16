"""Licences made by TALA Central (central/src/lib/licence.ts): signed, so they can be checked without internet.

An expired licence is only said. It never stops an analysis: a hospital must not be left without its tool in the middle
of a day.
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from datetime import date, timedelta

SOON = timedelta(days=30)


class NotALicence(Exception):
    pass


@dataclass(frozen=True)
class Licence:
    hospital: str
    plan: str
    expires: date  # included

    def state(self, today: date) -> str:
        if today > self.expires:
            return "expired"
        return "ending" if self.expires - today <= SOON else "valid"


def read(text: str, public_key: str) -> Licence:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        prefix, content, signature = text.strip().split(".")
        if prefix != "TALA1":
            raise NotALicence
        Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key)).verify(
            _decode(signature), f"{prefix}.{content}".encode())
        fields = json.loads(_decode(content))
        return Licence(fields["hospital"], fields["plan"], date.fromisoformat(fields["expires"]))
    except (ValueError, KeyError, TypeError, InvalidSignature) as exc:
        raise NotALicence from exc


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
