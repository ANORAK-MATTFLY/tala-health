"""The hospital server (packaging/tala_hospital_server.spec): one for the computers of a hospital, on its own network.

    tala-hospital-server            the administrator's menu: address and code, accounts
    tala-hospital-server prepare    create what is missing: certificate, database
    tala-hospital-server run        serve, until stopped

It holds the hospital's accounts. It has no model: each computer analyses its own images, and they are never sent here.
Its certificate, the database and the log are in `data_dir()`.
"""
from __future__ import annotations

import argparse
import contextlib
import os
import socket
import ssl
import sys
from datetime import UTC, datetime, timedelta
from getpass import getpass
from pathlib import Path

from tala.shared.log_file import log_to, shorten
from tala.shared.server_code import code_of, readable

PORT = 8443
CERTIFICATE = "certificate.pem"


def data_dir() -> Path:
    """For the computer, not a user. On Windows, the installer lets only administrators and the server read it."""
    if sys.platform == "win32":
        return Path(os.environ["PROGRAMDATA"]) / "TALA Health Server"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "TALA Health Server"
    return Path("/var/lib/tala-hospital-server")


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
    partial = path.with_suffix(".partial")
    partial.unlink(missing_ok=True)
    with open(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(content)
    partial.replace(path)  # in one step: never half a file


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


def prepare(folder: Path) -> None:
    import django
    from django.core.management import call_command

    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not (folder / CERTIFICATE).exists():
        create_certificate(folder / CERTIFICATE)
    os.environ["TALA_DATABASE"] = str(folder / "tala.sqlite3")
    os.environ["TALA_IS_HOSPITAL_SERVER"] = "1"
    # Any address: the code identifies the server, and the one given by the network may change.
    os.environ["TALA_ALLOWED_HOSTS"] = "*"
    os.environ["DJANGO_SETTINGS_MODULE"] = "tala.api.settings"
    django.setup()
    call_command("migrate", verbosity=0)


def run(folder: Path, port: int) -> None:
    import uvicorn
    from django.core.asgi import get_asgi_application

    import tala.api.hospital_server_urls  # noqa: F401  (Django would load it during the first login, which would be slow)

    certificate = folder / CERTIFICATE
    uvicorn.run(get_asgi_application(), host="0.0.0.0", port=port, lifespan="off", ssl_certfile=certificate,
                ssl_keyfile=certificate)


class Refused(Exception):
    """What was typed cannot be accepted; the message is for the administrator."""


def _ask_pin(question: str) -> str:
    pin = getpass(question) if sys.stdin.isatty() else input()
    if len(pin) != 4 or not (pin.isascii() and pin.isdigit()):
        raise Refused("Le code PIN doit avoir exactement 4 chiffres.")
    return pin


def _new_pin() -> str:
    pin = _ask_pin("Code PIN (4 chiffres, rien ne s'affiche) : ")
    if pin != _ask_pin("Le même code PIN, encore une fois : "):
        raise Refused("Les deux codes PIN sont différents.")
    return pin


def _ask_account():
    from tala.accounts.models import Hospital

    account = Hospital.objects.filter(username=Hospital.username_for(input("Nom du compte : "))).first()
    if account is None:
        raise Refused("Aucun compte n'a ce nom.")
    return account


def show_accounts() -> None:
    from tala.accounts.models import Hospital

    accounts = Hospital.objects.order_by("name")
    for account in accounts:
        print(f"  - {account.name}{'' if account.is_active else ' (fermé)'}")
    if not accounts:
        print("Aucun compte.")


def create_account() -> None:
    from tala.accounts.models import Hospital

    name = input("Nom de l'hôpital : ").strip()
    username = Hospital.username_for(name)
    if not username or len(name) > 200 or len(username) > 200:
        raise Refused("Ce nom ne convient pas : il faut au moins une lettre ou un chiffre, et 200 caractères au plus.")
    if Hospital.objects.filter(username=username).exists():
        raise Refused("Un compte a déjà ce nom. Ajoutez la ville ou le service, par exemple.")
    Hospital.objects.create_hospital(name, _new_pin())
    print(f"Compte créé : {name}")


def change_pin() -> None:
    account = _ask_account()
    account.set_password(_new_pin())
    account.save()
    print(f"Code PIN changé : {account.name}")


def close_or_reopen() -> None:
    account = _ask_account()
    account.is_active = not account.is_active
    account.save()
    print(f"Compte {'rouvert' if account.is_active else 'fermé'} : {account.name}")


def show_identity(folder: Path, port: int) -> None:
    print("À saisir sur chaque poste, dans TALA Health > Réglages > Serveur de l'hôpital :")
    found = addresses()
    for address in found:
        print(f"  Adresse : {address}:{port}")
    if not found:
        print("  Adresse : aucune, cet ordinateur n'est connecté à aucun réseau")
    print(f"  Code    : {readable(server_code(folder))}")


def menu(folder: Path, port: int) -> None:
    actions = {"1": ("Voir les comptes", show_accounts), "2": ("Créer un compte", create_account),
               "3": ("Changer le code PIN d'un compte", change_pin),
               "4": ("Fermer ou rouvrir un compte", close_or_reopen)}
    print("Serveur TALA Health de l'hôpital\n")
    show_identity(folder, port)
    while True:
        print()
        for key, (title, _) in actions.items():
            print(f"{key}. {title}")
        print("0. Quitter")
        try:
            choice = input("Votre choix : ").strip()
            print()
            if choice == "0":
                return
            if choice in actions:
                actions[choice][1]()
        except Refused as exc:
            print(exc)
        except (EOFError, KeyboardInterrupt):
            return


def _restarted_as_administrator() -> bool:
    """Windows: the accounts are closed to other users, so ask for the rights (its usual question) in a new window."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    import ctypes

    if ctypes.windll.shell32.IsUserAnAdmin():
        return False
    ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, None, None, 1)
    return True


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="tala-hospital-server")
    parser.add_argument("command", nargs="?", choices=["menu", "prepare", "run"], default="menu")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    folder = args.data_dir or data_dir()

    if args.command == "menu" and not args.data_dir and _restarted_as_administrator():
        return
    if args.command == "run":
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        shorten(folder / "server.log")
        log_to(folder / "server.log")
    prepare(folder)
    if args.command == "run":
        run(folder, args.port)
    elif args.command == "menu":
        menu(folder, args.port)


if __name__ == "__main__":
    main()
