"""The code that identifies a hospital server: 16 letters and digits made from its HTTPS certificate.

No authority can certify a server on a hospital's own network. So the administrator copies this code from the server to
each computer, which then refuses any other server. The app computes it too: client/lib/core/hospital_server.dart.
"""
from __future__ import annotations

import base64
import hashlib
import re


def code_of(certificate: bytes) -> str:
    """`certificate` is in DER form. 80 bits of its hash: too many to make another certificate with the same code."""
    return base64.b32encode(hashlib.sha256(certificate).digest())[:16].decode()


def readable(code: str) -> str:
    return "-".join(code[i:i + 4] for i in range(0, 16, 4))


def normalise(code: str) -> str:
    """As typed: "k7qf-2m9x ..." -> "K7QF2M9X..."."""
    return re.sub(r"[^A-Z0-9]", "", code.upper())
