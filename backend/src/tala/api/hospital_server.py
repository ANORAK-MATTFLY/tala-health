"""The hospital server (packaging/tala_hospital_server.spec): one for the computers of a hospital, on its own network.

    tala-hospital-server            the administrator's menu: address and code, accounts, log, backups
    tala-hospital-server prepare    create the certificate and the backup code, when missing
    tala-hospital-server run        serve, until stopped
    tala-hospital-server backup     make a backup now, while it runs: the installer of a new version does it first

It holds the accounts and the access log, in its own PostgreSQL (hospital_database.py), and backs them up every day
(hospital_backup.py). It has no model: each computer analyses its own images, and they are never sent here.
The menu changes nothing until the server is running: only `run` starts PostgreSQL. Everything is in `data_dir()`.
"""
from __future__ import annotations

import argparse
import contextlib
import logging
import os
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from getpass import getpass
from pathlib import Path

from tala.api import before_update, hospital_backup, hospital_database
from tala.api.hospital_backup import BackupProblem
from tala.shared.config import version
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
    hospital_database.write_private(path, content.decode("ascii"))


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
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not (folder / CERTIFICATE).exists():
        create_certificate(folder / CERTIFICATE)
    hospital_backup.prepare(folder)


def _use_django(folder: Path, postgres_port: int) -> None:
    import django

    os.environ["TALA_POSTGRES_PORT"] = str(postgres_port)
    os.environ["TALA_POSTGRES_PASSWORD"] = hospital_database.password(folder)
    os.environ["TALA_IS_HOSPITAL_SERVER"] = "1"
    os.environ["TALA_UPDATES_DIR"] = str(folder / "updates")
    # Any address: the code identifies the server, and the one given by the network may change.
    os.environ["TALA_ALLOWED_HOSTS"] = "*"
    os.environ["DJANGO_SETTINGS_MODULE"] = "tala.api.settings"
    django.setup()


def run(folder: Path, port: int) -> None:
    import uvicorn

    # uvicorn ends the program with the signal it received: without this, PostgreSQL would be left running.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    postgres_port = hospital_database.start(folder)
    try:
        _use_django(folder, postgres_port)
        from django.core.asgi import get_asgi_application
        from django.core.management import call_command

        _back_up_before_update(folder, postgres_port)
        call_command("migrate", verbosity=0)
        import tala.api.hospital_server_urls  # noqa: F401  (Django would load it during the first login: too slow)
        from tala.central import service as central
        from tala.updates import service as updates

        hospital_database.announce(folder, postgres_port)
        threading.Thread(target=_watch, args=(folder, postgres_port), daemon=True).start()
        central.start(status=lambda: _status(folder))
        updates.need("server")
        updates.start(central.update_url)
        threading.Thread(target=_back_up_daily, args=(folder, postgres_port), daemon=True).start()
        certificate = folder / CERTIFICATE
        uvicorn.run(get_asgi_application(), host="0.0.0.0", port=port, lifespan="off", ssl_certfile=certificate,
                    ssl_keyfile=certificate)
    finally:
        hospital_database.stop(folder)


def _back_up_before_update(folder: Path, postgres_port: int) -> None:
    """The installer has normally just made one. When this fails, the database is left as it is and the server stops."""
    made = hospital_backup.last(folder)
    just_made = made is not None and timedelta(0) <= datetime.now() - made < timedelta(hours=1)
    if before_update.will_convert() and not just_made:
        hospital_backup.create(folder, postgres_port, before_update.LABEL)


def _status(folder: Path) -> dict:
    """For TALA Central: is this server well?"""
    from tala.accounts.models import Account

    made = hospital_backup.last(folder)
    problem = "late" if hospital_backup.late(folder) else hospital_backup.state(folder).get("problem", "")
    return {"accounts": Account.objects.filter(is_active=True).count(), "backup_problem": problem[:300],
            "last_backup": made.astimezone().isoformat() if made else None}


def _watch(folder: Path, postgres_port: int) -> None:
    """Stops everything, for Windows to start it again, when PostgreSQL has stopped or a backup was restored."""
    def written() -> tuple[int, int]:  # not its content: the same certificate comes back with an older database
        file = (folder / CERTIFICATE).stat()
        return file.st_mtime_ns, file.st_ino

    certificate, failures = written(), 0
    while failures < 3 and written() == certificate:
        time.sleep(5)
        try:
            socket.create_connection(("127.0.0.1", postgres_port), timeout=5).close()
            failures = 0
        except OSError:
            failures += 1
    logging.getLogger("tala").error("PostgreSQL has stopped" if failures else "A backup was restored")
    hospital_database.stop(folder)
    os._exit(1)


def _back_up_daily(folder: Path, postgres_port: int) -> None:
    log = logging.getLogger("tala")
    while True:
        try:
            if hospital_backup.due(folder):
                log.info("Backed up to %s", hospital_backup.create(folder, postgres_port).name)
        except Exception:
            log.exception("The backup failed")  # tried again below
        time.sleep(600)


def _ask_pin(question: str) -> str:
    return getpass(question) if sys.stdin.isatty() else input()


def _new_pin() -> str:
    from tala.accounts.service import Refused

    pin = _ask_pin("Code PIN (4 chiffres, rien ne s'affiche) : ")
    if pin != _ask_pin("Le même code PIN, encore une fois : "):
        raise Refused("Les deux codes PIN sont différents.")
    return pin


def _ask_role() -> str:
    from tala.accounts.models import Role
    from tala.accounts.service import Refused

    print("  1. Médecin : analyse les images\n  2. Administrateur : gère aussi les comptes et voit le journal")
    roles = {"1": Role.DOCTOR, "2": Role.ADMINISTRATOR}
    choice = input("Rôle : ").strip()
    if choice not in roles:
        raise Refused("Tapez 1 ou 2.")
    return roles[choice]


def _ask_account():
    from tala.accounts.models import Account
    from tala.accounts.service import Refused

    account = Account.objects.filter(username=Account.username_for(input("Nom du compte : "))).first()
    if account is None:
        raise Refused("Aucun compte n'a ce nom.")
    return account


def show_accounts() -> None:
    from tala.accounts.models import Account

    accounts = Account.objects.order_by("username")
    for account in accounts:
        print(f"  - {account.name}, {account.get_role_display()}{'' if account.is_active else ' (fermé)'}")
    if not accounts:
        print("Aucun compte. Créez d'abord celui d'un administrateur.")


def create_account() -> None:
    from tala.accounts import service

    name = input("Nom de la personne : ")
    account = service.create(name, _new_pin(), _ask_role(), by=service.SERVER)
    print(f"Compte créé : {account.name}, {account.get_role_display()}")


def change_pin() -> None:
    from tala.accounts import service

    account = _ask_account()
    service.change_pin(account, _new_pin(), by=service.SERVER)
    print(f"Code PIN changé : {account.name}")


def change_role() -> None:
    from tala.accounts import service

    account = _ask_account()
    service.change_role(account, _ask_role(), by=service.SERVER)
    print(f"{account.name} : {account.get_role_display()}")


def close_or_reopen() -> None:
    from tala.accounts import service

    account = _ask_account()
    service.set_active(account, not account.is_active, by=service.SERVER)
    print(f"Compte {'rouvert' if account.is_active else 'fermé'} : {account.name}")


def show_log() -> None:
    from django.utils.timezone import localtime

    from tala.accounts.models import Event

    for e in reversed(Event.objects.order_by("-at", "-pk")[:40]):
        details = ", ".join(x for x in (e.about, e.computer) if x)
        line = f"  {localtime(e.at):%d/%m/%Y %H:%M}  {e.who} : {e.get_action_display()}"
        print(f"{line} ({details})" if details else line)


def show_backups(folder: Path) -> None:
    made, state = hospital_backup.last(folder), hospital_backup.state(folder)
    print(f"Dernière sauvegarde : {f'{made:%d/%m/%Y %H:%M}' if made else 'aucune pour le moment'}")
    if state.get("copy_to"):
        print(f"Copiées dans : {state['copy_to']}")
    else:
        print("ATTENTION : aucune copie sur un autre disque. Si cet ordinateur tombe en panne, tout est perdu.")
    if state.get("problem"):
        print(f"ATTENTION : {state['problem']}")


def backup_settings(folder: Path, postgres_port: int) -> None:
    print(f"Code de sauvegarde : {hospital_backup.code(folder)}")
    print("Notez-le et gardez-le ailleurs que sur cet ordinateur : sans lui, aucune sauvegarde ne peut être "
          "restaurée.\n")
    target = input("Dossier sur un autre disque où copier les sauvegardes (vide : ne rien changer) : ")
    target = target.strip().strip('"')
    if target:
        hospital_backup.copy_to(folder, target)
    file = hospital_backup.create(folder, postgres_port)
    print(f"Sauvegarde faite : {file}")
    show_backups(folder)


def restore_backup(folder: Path, postgres_port: int) -> bool:
    """True when done: the server then starts again."""
    from django.db import connections

    files = hospital_backup.existing(folder)
    for file in files[:5]:
        print(f"  {file}")
    file = input("Fichier de sauvegarde (chemin complet) : ").strip().strip('"')
    backup_code = input("Code de sauvegarde : ")
    if input("Les comptes et le journal actuels seront remplacés. Tapez OUI pour continuer : ").strip() != "OUI":
        print("Rien n'a été changé.")
        return False
    connections.close_all()
    hospital_backup.restore(folder, postgres_port, Path(file), backup_code)
    print("Sauvegarde restaurée. Le serveur redémarre : attendez deux minutes avant de rouvrir ce programme.")
    return True


def updates_menu() -> bool:
    """True when the installer of a new version was started: this menu must then close."""
    from tala.accounts.service import SERVER
    from tala.updates import service

    state = service.state("server")
    if state["available"] is None:
        print(f"Version installée : {version()}. Aucune mise à jour connue.")
        target = input("Dossier d'une clé USB de l'équipe TALA (vide : retour) : ").strip().strip('"')
        if not target:
            return False
        manifest, copied = service.import_from(Path(target))
        print(f"Version {manifest.version} copiée pour : {', '.join(copied) or 'aucun ordinateur'}.")
        state = service.state("server")
    available = state["available"]
    if available is None:
        return False
    print(f"Version {available['version']} (installée : {version()}). {available['notes']}")
    if not state["approved"]:
        print("Autorisée, elle pourra être installée sur ce serveur et sur chaque poste. Rien ne s'installe tout seul.")
        if input("Tapez OUI pour l'autoriser : ").strip() != "OUI":
            return False
        service.approve(SERVER)
        state = service.state("server")
    if available["version"] == version():
        print("Ce serveur est à jour. Les postes la proposent à la prochaine connexion.")
        return False
    if not state["ready"]:
        print(f"Téléchargement : {state['progress']:.0%}. {state['problem']}")
        print("Revenez plus tard, ou utilisez une clé USB.")
        target = input("Dossier de la clé USB (vide : retour) : ").strip().strip('"')
        if not target or "server" not in service.import_from(Path(target))[1]:
            return False
    if input("Installer maintenant sur ce serveur ? Une sauvegarde est faite avant. Tapez OUI : ").strip() != "OUI":
        return False
    subprocess.Popen([str(service.installer("server"))])
    return True


def show_identity(folder: Path, port: int) -> None:
    print("À saisir sur chaque poste, dans TALA Health > Réglages > Serveur de l'hôpital :")
    found = addresses()
    for address in found:
        print(f"  Adresse : {address}:{port}")
    if not found:
        print("  Adresse : aucune, cet ordinateur n'est connecté à aucun réseau")
    print(f"  Code    : {readable(server_code(folder))}")
    print(f"Version du serveur : {version()}")


def menu(folder: Path, port: int) -> None:
    print("Serveur TALA Health de l'hôpital\n")
    postgres_port = _wait_for_server(folder)
    if postgres_port is None:
        print("Le serveur n'a pas démarré. Redémarrez cet ordinateur. Si cela continue, envoyez le fichier\n"
              f"{folder / 'server.log'} à la personne qui vous a donné ce programme.")
        with contextlib.suppress(EOFError, KeyboardInterrupt):
            input("\nAppuyez sur Entrée pour fermer.")
        raise SystemExit(1)
    _use_django(folder, postgres_port)
    from tala.accounts.service import Refused
    from tala.updates.service import UpdateProblem

    show_identity(folder, port)
    print()
    show_backups(folder)
    actions = {"1": ("Voir les comptes", show_accounts), "2": ("Créer un compte", create_account),
               "3": ("Changer le code PIN d'un compte (le débloque aussi)", change_pin),
               "4": ("Changer le rôle d'un compte", change_role),
               "5": ("Fermer ou rouvrir un compte", close_or_reopen), "6": ("Voir le journal", show_log),
               "7": ("Sauvegarder, et choisir où copier les sauvegardes",
                     lambda: backup_settings(folder, postgres_port)),
               "8": ("Restaurer une sauvegarde", lambda: restore_backup(folder, postgres_port)),
               "9": ("Mises à jour", updates_menu)}
    while True:
        print()
        for key, (title, _) in actions.items():
            print(f"{key}. {title}")
        print("0. Quitter")
        try:
            choice = input("Votre choix : ").strip()
            print()
            if choice == "0" or (choice in actions and actions[choice][1]()):
                return
        except (Refused, BackupProblem, UpdateProblem) as exc:
            print(exc)
        except (EOFError, KeyboardInterrupt):
            return


def _wait_for_server(folder: Path) -> int | None:
    """The port of its PostgreSQL. The first start takes a while: PostgreSQL creates its files."""
    deadline = time.time() + 120
    port = hospital_database.port_in_use(folder)
    if port is None:
        print("Le serveur démarre...\n", flush=True)
    while port is None and time.time() < deadline:
        time.sleep(1)
        port = hospital_database.port_in_use(folder)
    return port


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
    parser.add_argument("command", nargs="?", choices=["menu", "prepare", "run", "backup"], default="menu")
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
    if args.command == "menu":
        menu(folder, args.port)
        return
    if args.command == "backup":
        postgres_port = hospital_database.port_in_use(folder)
        if postgres_port is None:
            raise SystemExit("The server is not running")
        print(hospital_backup.create(folder, postgres_port, before_update.LABEL))
        return
    prepare(folder)
    if args.command == "run":
        try:
            run(folder, args.port)
        except Exception:
            logging.getLogger("tala").exception("Stopped")
            raise SystemExit(1) from None


if __name__ == "__main__":
    main()
