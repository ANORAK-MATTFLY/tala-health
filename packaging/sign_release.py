"""Sign a release, on a computer of the TALA team. The private key must never be on GitHub, a server or in a hospital.

    make sign-release VERSION=1.2.0 NOTES="Ce qui change"       # what is used for each release

This is `release` below: it downloads the installers of a version published on GitHub, checks them, and signs them.

    cd backend
    uv run python ../packaging/sign_release.py key ~/tala-update.key            # once: makes the key
    uv run python ../packaging/sign_release.py release 1.2.0 "Ce qui change" --url https://files.example.org/1.2.0
    uv run python ../packaging/sign_release.py sign ~/tala-update.key 1.2.0 ../installers "Ce qui change"

`sign` takes installers that are already in a folder, and writes tala-1.2.0.talaupdate next to them. --url is where
hospitals download them; without it, the update only works from a USB stick. The notes are in French, for the hospitals.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tala.updates.manifest import PREFIX, NotAnUpdate, read

INSTALLERS = {"windows": "TALA-Health-Setup.exe", "macos": "TALA-Health.dmg", "server": "TALA-Health-Server-Setup.exe"}
REPO = Path(__file__).resolve().parents[1]
PUBLIC_KEY = REPO / "backend" / "config" / "update_key.txt"
FOLDER = REPO / "client" / "build" / "releases"  # ignored by git


def encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def public_part(key: Ed25519PrivateKey) -> str:
    return base64.b64encode(key.public_key().public_bytes_raw()).decode()


def fingerprint(file: Path) -> str:
    with open(file, "rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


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
            files[system] = {"name": name, "size": installer.stat().st_size, "sha256": fingerprint(installer),
                             "url": f"{url.rstrip('/')}/{name}" if url else ""}
    content = {"version": version, "notes": notes, "files": files}
    signed = f"{PREFIX}.{encode(json.dumps(content, ensure_ascii=False).encode())}"
    text = f"{signed}.{encode(key.sign(signed.encode()))}"
    try:
        read(text, PUBLIC_KEY.read_text(encoding="ascii").strip())  # as a hospital will
    except NotAnUpdate:
        sys.exit("Hospitals would refuse this. Either the key is not the one of backend/config/update_key.txt, or the "
                 "version is not X.Y.Z, the folder has no installer, or --url does not start with https://.")
    target = folder / f"tala-{version}.talaupdate"
    target.write_text(text + "\n", encoding="ascii")
    print(f"{target}: version {version} for {', '.join(files)}\nHospitals will read: {notes}")
    return target


def github(*args: str) -> str:
    try:
        return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout
    except FileNotFoundError:
        sys.exit("The GitHub command line is missing: https://cli.github.com")
    except subprocess.CalledProcessError as exc:
        sys.exit(f"gh {' '.join(args[:3])}: {exc.stderr.strip()}")


def fetch(version: str, folder: Path) -> None:
    """The installers of a published version, the same as GitHub built."""
    release = json.loads(github("release", "view", f"v{version}", "--json", "assets,isDraft"))
    assets = {asset["name"]: asset for asset in release["assets"]}
    missing = [name for name in INSTALLERS.values() if name not in assets]
    if release["isDraft"] or missing:
        why = "it is a draft" if release["isDraft"] else f"missing {', '.join(missing)}"
        sys.exit(f"v{version} is not ready: {why}.")
    folder.mkdir(parents=True, exist_ok=True)
    for name in INSTALLERS.values():
        file = folder / name
        expected = assets[name]["digest"].removeprefix("sha256:")
        if not (file.is_file() and fingerprint(file) == expected):
            print(f"Downloading {name} ({assets[name]['size'] / 1e6:.0f} MB)")
            github("release", "download", f"v{version}", "--pattern", name, "--dir", str(folder), "--clobber")
            if fingerprint(file) != expected:
                sys.exit(f"{name} is not the file that GitHub built. Try again; do not use it.")


def release(key_file: Path, version: str, folder: Path, notes: str, url: str) -> None:
    if not key_file.is_file():
        sys.exit(f"The key is not here: {key_file}. Only the person who keeps it can sign (docs/updates.md).")
    fetch(version, folder)
    made = sign(key_file, version, folder, notes, url)
    print("\nTo give it to hospitals:")
    if url:
        print(f"1. Put the three installers of {folder}\n   at {url}\n"
              f"2. TALA Central > Versions: announce {version} with {made.name}")
    else:
        print(f"- USB stick: copy everything in {folder} to one folder of it\n"
              "- By internet: sign again with --url, the private address where hospitals download the installers")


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
    published = commands.add_parser("release")
    published.add_argument("version")
    published.add_argument("notes")
    published.add_argument("--url", default="")
    published.add_argument("--key", type=Path, default=Path.home() / "tala-update.key")
    published.add_argument("--folder", type=Path)
    args = parser.parse_args()
    if args.command == "key":
        make_key(args.file)
    elif args.command == "release":
        version = args.version.removeprefix("v")
        release(args.key, version, args.folder or FOLDER / version, args.notes, args.url)
    else:
        sign(args.key, args.version, args.folder, args.notes, args.url)


if __name__ == "__main__":
    main()
