"""Sign a release, on a computer of the TALA team. The private key must never be on GitHub, a server or in a hospital.

    make sign-release VERSION=1.2.0 NOTES="Ce qui change"       # what is used for each release

This is `release` below: it downloads the installers of a version published on GitHub, checks them, and signs them.

    cd backend
    uv run python ../packaging/sign_release.py key ~/tala-update.key            # once: makes the key
    uv run python ../packaging/sign_release.py release 1.2.0 "Ce qui change"
    uv run python ../packaging/sign_release.py sign ~/tala-update.key 1.2.0 ../installers "Ce qui change"
    uv run python ../packaging/sign_release.py model 1.1.0 "Ce qui change"      # a model: it has its own versions

`sign` takes installers that are already in a folder, and writes tala-1.2.0.talaupdate next to them. The notes are in
French, for the hospitals. They download the installers through TALA Central; --url gives another place, if needed.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tala.breast.infrastructure.model_card import WrongModelCard, load_alert_policy
from tala.updates import release_notes
from tala.updates.installed_model import FORMAT, BadModel, Models
from tala.updates.manifest import APP, MODEL, Kind, NotAnUpdate, read

INSTALLERS = {"windows": "TALA-Health-Setup.exe", "macos": "TALA-Health.dmg", "server": "TALA-Health-Server-Setup.exe"}
# Without the model, for computers that already have one.
UPDATES = {"windows-app": "TALA-Health-Update.exe", "macos-app": "TALA-Health-Update.dmg"}
REPO = Path(__file__).resolve().parents[1]
PUBLIC_KEY = REPO / "backend" / "config" / "update_key.txt"
FOLDER = REPO / "client" / "build" / "releases"  # ignored by git
NOTES = REPO / "client" / "assets" / "release_notes"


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


def sign(key_file: Path, version: str, folder: Path, notes: str, url: str, notes_folder: Path = NOTES) -> Path:
    """With the full release notes of the version, which administrators read before allowing it."""
    full = release_notes.read(version, notes_folder)
    if not full:
        sys.exit(f"No release notes for {version} in {notes_folder}: write them first (release-notes skill).")
    return _sign(key_file, APP, version, folder, notes, url, INSTALLERS | UPDATES,
                 {"model_format": FORMAT, "release_notes": full})


def _sign(key_file: Path, kind: Kind, version: str, folder: Path, notes: str, url: str, names: dict[str, str],
          more: dict) -> Path:
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(key_file.read_text(encoding="ascii")))
    files = {}
    for system, name in names.items():
        installer = folder / name
        if installer.is_file():
            files[system] = {"name": name, "size": installer.stat().st_size, "sha256": fingerprint(installer),
                             "url": f"{url.rstrip('/')}/{name}" if url else ""}
    content = {"version": version, "notes": notes, "files": files, **more}
    signed = f"{kind.prefix}.{encode(json.dumps(content, ensure_ascii=False).encode())}"
    text = f"{signed}.{encode(key.sign(signed.encode()))}"
    try:
        read(text, PUBLIC_KEY.read_text(encoding="ascii").strip())  # as a hospital will
    except NotAnUpdate:
        sys.exit("Hospitals would refuse this. Either the key is not the one of backend/config/update_key.txt, or the "
                 "version is not X.Y.Z, the folder has no installer, or --url does not start with https://.")
    target = folder / f"tala-{'' if kind is APP else 'model-'}{version}.talaupdate"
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
    _fetch(f"v{version}", list(INSTALLERS.values()), list(UPDATES.values()), folder)


def _fetch(tag: str, needed: list[str], others: list[str], folder: Path) -> None:
    release = json.loads(github("release", "view", tag, "--json", "assets,isDraft"))
    assets = {asset["name"]: asset for asset in release["assets"]}
    missing = [name for name in needed if name not in assets]
    if release["isDraft"] or missing:
        why = "it is a draft" if release["isDraft"] else f"missing {', '.join(missing)}"
        sys.exit(f"{tag} is not ready: {why}.")
    folder.mkdir(parents=True, exist_ok=True)
    for name in [*needed, *(name for name in others if name in assets)]:
        file = folder / name
        expected = assets[name]["digest"].removeprefix("sha256:")
        if not (file.is_file() and fingerprint(file) == expected):
            print(f"Downloading {name} ({assets[name]['size'] / 1e6:.0f} MB)")
            github("release", "download", tag, "--pattern", name, "--dir", str(folder), "--clobber")
            if fingerprint(file) != expected:
                sys.exit(f"{name} is not the file that GitHub built. Try again; do not use it.")


def release(key_file: Path, version: str, folder: Path, notes: str, url: str) -> None:
    if not key_file.is_file():
        sys.exit(f"The key is not here: {key_file}. Only the person who keeps it can sign (docs/updates.md).")
    fetch(version, folder)
    made = sign(key_file, version, folder, notes, url)
    print("\nTo give it to hospitals:")
    print(f"- By internet: TALA Central > Versions: announce {version} with the file\n  {made}")
    if url:
        print(f"  First put the three installers of that folder at {url}")
    print(f"- USB stick: copy everything in {folder} to one folder of it")


def sign_model(key_file: Path, version: str, folder: Path, notes: str) -> Path:
    """Only a package that a computer can install, with the figures of its evaluation: hospitals decide on them."""
    name = f"tala-model-{version}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        try:
            Models(Path(tmp)).install(folder / name, version)
            card = Path(tmp) / version / "card.json"
            head = card.with_name("head.pt")
            policy = load_alert_policy(card, head if head.is_file() else None)
        except (BadModel, WrongModelCard, KeyError, ValueError) as exc:
            sys.exit(f"{name} cannot be used: {exc}")
    measured = policy.performance
    evaluation = {"sensitivity": measured.sensitivity, "specificity": measured.specificity,
                  "breasts": sum(measured.counts.values()), "patients": measured.patients,
                  "african_patients": measured.african_patients}
    print(f"Evaluation shown to the hospitals: {json.dumps(evaluation, ensure_ascii=False)}")
    return _sign(key_file, MODEL, version, folder, notes, "", {"model": name},
                 {"model_format": FORMAT, "evaluation": evaluation})


def release_model(key_file: Path, version: str, folder: Path, notes: str) -> None:
    if not key_file.is_file():
        sys.exit(f"The key is not here: {key_file}. Only the person who keeps it can sign (docs/updates.md).")
    _fetch(f"model-v{version}", [f"tala-model-{version}.zip"], [], folder)
    made = sign_model(key_file, version, folder, notes)
    print(f"\nTo give it to hospitals: TALA Central > Versions, with the file\n  {made}\n"
          f"or a USB stick with everything in {folder}. An administrator of each hospital must then allow it.")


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
    model = commands.add_parser("model")
    model.add_argument("version")
    model.add_argument("notes")
    model.add_argument("--key", type=Path, default=Path.home() / "tala-update.key")
    model.add_argument("--folder", type=Path)
    args = parser.parse_args()
    if args.command == "key":
        make_key(args.file)
    elif args.command == "release":
        version = args.version.removeprefix("v")
        release(args.key, version, args.folder or FOLDER / version, args.notes, args.url)
    elif args.command == "model":
        release_model(args.key, args.version, args.folder or FOLDER / f"model-{args.version}", args.notes)
    else:
        sign(args.key, args.version, args.folder, args.notes, args.url)


if __name__ == "__main__":
    main()
