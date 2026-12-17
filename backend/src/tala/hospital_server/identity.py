"""How the computers of the hospital find this server, and recognise it: its addresses, its certificate and its code."""
from __future__ import annotations

import contextlib
import socket
import ssl
from datetime import UTC, datetime, timedelta
from pathlib import Path

from tala.hospital_server.database import write_private
from tala.shared.server_code import code_of

CERTIFICATE = "certificate.pem"


def create_certificate(path: Path) -> None:
    """Certificate and private key in one file. The computers recognise it by its code, which changes with it: so it is
    made once, and does not expire in practice."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "TALA Health")])
    now = datetime.now(UTC)
    # Valid in the past too: the clock of a computer without internet may be wrong.
    certificate = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                   .serial_number(x509.random_serial_number())
                   .not_valid_before(now - timedelta(days=3650)).not_valid_after(now + timedelta(days=36500))
                   .sign(key, hashes.SHA256()))
    content = certificate.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    write_private(path, content.decode("ascii"))


def server_code(folder: Path) -> str:
    pem = (folder / CERTIFICATE).read_text(encoding="ascii")
    return code_of(ssl.PEM_cert_to_DER_cert(pem[:pem.index("-----BEGIN PRIVATE KEY-----")]))


def addresses() -> list[str]:
    """This computer's addresses on its networks, the main one first."""
    found = []
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(("10.255.255.255", 1))  # sends nothing: only asks which address would be used
        found.append(sock.getsockname()[0])
    with contextlib.suppress(OSError):
        found += [info[4][0] for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    return [a for a in dict.fromkeys(found) if not a.startswith("127.")]
