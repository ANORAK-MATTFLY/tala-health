"""Sign a release, on a computer of the TALA team. The private key must never be on GitHub, a server or in a hospital.

    cd backend
    uv run python ../packaging/sign_release.py key ~/tala-update.key            # once: makes the key
    uv run python ../packaging/sign_release.py sign ~/tala-update.key 1.2.0 ../installers "What changes" \\
        --url https://files.example.org/1.2.0

`sign` takes the installers of that folder, as GitHub's release has them, and writes tala-1.2.0.talaupdate next to them.
--url is where hospitals download them; without it, the update only works from a USB stick.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tala.updates.manifest import PREFIX, read

INSTALLERS = {"windows": "TALA-Health-Setup.exe", "macos": "TALA-Health.dmg", "server": "TALA-Health-Server-Setup.exe"}
PUBLIC_KEY = Path(__file__).resolve().parents[1] / "backend" / "config" / "update_key.txt"


def encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def public_part(key: Ed25519PrivateKey) -> str:
    return base64.b64encode(key.public_key().public_bytes_raw()).decode()


def make_key(file: Path) -> None:
    if PUBLIC_KEY.read_text(encoding="ascii").strip():
        sys.exit(f"{PUBLIC_KEY} already has a key. Hospitals refuse updates signed with another: do not replace it.")
    key = Ed25519PrivateKey.generate()
    with open(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as output:
        output.write(base64.b64encode(key.private_bytes_raw()).decode() + "\n")
    PUBLIC_KEY.write_text(public_part(key) + "\n", encoding="ascii")
    print(f"Private key: {file}. Keep a copy on a USB stick in a safe. If it is lost, hospitals can no longer be\n"
          "updated this way; if it is stolen, someone else can send them updates.\n"
          f"Public key: {PUBLIC_KEY}, to commit: the next version will know it.")


def sign(key_file: Path, version: str, folder: Path, notes: str, url: str) -> Path:
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(key_file.read_text(encoding="ascii")))
    files = {}
    for system, name in INSTALLERS.items():
        installer = folder / name
        if installer.is_file():
            with open(installer, "rb") as content:
                digest = hashlib.file_digest(content, "sha256").hexdigest()
            files[system] = {"name": name, "size": installer.stat().st_size, "sha256": digest,
                             "url": f"{url.rstrip('/')}/{name}" if url else ""}
    content = {"version": version, "notes": notes, "files": files}
    signed = f"{PREFIX}.{encode(json.dumps(content, ensure_ascii=False).encode())}"
    text = f"{signed}.{encode(key.sign(signed.encode()))}"
    read(text, PUBLIC_KEY.read_text(encoding="ascii").strip() or public_part(key))  # as a hospital will
    target = folder / f"tala-{version}.talaupdate"
    target.write_text(text + "\n", encoding="ascii")
    print(f"{target}: version {version} for {', '.join(files)}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("key").add_argument("file", type=Path)
    signing = commands.add_parser("sign")
    signing.add_argument("key", type=Path)
    signing.add_argument("version")
    signing.add_argument("folder", type=Path)
    signing.add_argument("notes")
    signing.add_argument("--url", default="")
    args = parser.parse_args()
    if args.command == "key":
        make_key(args.file)
    else:
        sign(args.key, args.version, args.folder, args.notes, args.url)


if __name__ == "__main__":
    main()
