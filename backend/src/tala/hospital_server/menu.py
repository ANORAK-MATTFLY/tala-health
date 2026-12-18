"""The administrator's menu of the hospital server, in a terminal. It talks to the same database as the server."""
from __future__ import annotations

import subprocess
import sys
from getpass import getpass
from pathlib import Path

from django.db import connections
from django.utils.timezone import localtime

from tala.accounts import service
from tala.accounts.models import Account, Event, Role
from tala.accounts.service import SERVER, Refused
from tala.central import service as central
from tala.hospital_server import backup
from tala.hospital_server.backup import BackupProblem
from tala.hospital_server.identity import addresses, server_code
from tala.shared.config import version
from tala.shared.server_code import readable
from tala.updates import release_notes
from tala.updates import service as updates
from tala.updates.manifest import MODEL
from tala.updates.service import UpdateProblem


def show(folder: Path, port: int, postgres_port: int) -> None:
    """Until the administrator leaves it, or an action closes it by returning True."""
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
               "9": ("Mises à jour", update), "10": ("Notes de version", show_release_notes)}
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


def show_identity(folder: Path, port: int) -> None:
    print("À saisir sur chaque poste, dans TALA Health > Réglages > Serveur de l'hôpital :")
    found = addresses()
    for address in found:
        print(f"  Adresse : {address}:{port}")
    if not found:
        print("  Adresse : aucune, cet ordinateur n'est connecté à aucun réseau")
    print(f"  Code    : {readable(server_code(folder))}")
    print(f"Version du serveur : {version()}")


def show_release_notes() -> None:
    """Those of the version in use, then of any other: of the server and of the app, as they have the same versions."""
    known = release_notes.versions()
    wanted = version() if version() in known else ""
    if not wanted:
        print(f"Version du serveur : {version()}. Ses notes ne sont pas dans ce programme.")
    while True:
        if wanted:
            print(f"\n{release_notes.as_text(release_notes.read(wanted))}\n")
        print(f"Autres versions : {', '.join(v for v in known if v != wanted)}")
        wanted = input("Version à lire (vide : retour) : ").strip()
        if not wanted:
            return
        if wanted not in known:
            print("Pas de notes pour cette version.")
            wanted = ""


# --- Questions

def _ask_pin(question: str) -> str:
    return getpass(question) if sys.stdin.isatty() else input()


def _new_pin() -> str:
    pin = _ask_pin("Code PIN (4 chiffres, rien ne s'affiche) : ")
    if pin != _ask_pin("Le même code PIN, encore une fois : "):
        raise Refused("Les deux codes PIN sont différents.")
    return pin


def _ask_role() -> str:
    print("  1. Médecin : analyse les images\n  2. Administrateur : gère aussi les comptes et voit le journal")
    roles = {"1": Role.DOCTOR, "2": Role.ADMINISTRATOR}
    choice = input("Rôle : ").strip()
    if choice not in roles:
        raise Refused("Tapez 1 ou 2.")
    return roles[choice]


def _ask_account() -> Account:
    account = Account.objects.filter(username=Account.username_for(input("Nom du compte : "))).first()
    if account is None:
        raise Refused("Aucun compte n'a ce nom.")
    return account


def _ask_path(question: str) -> str:
    """Windows puts quotes around a path that is dropped on the window."""
    return input(question).strip().strip('"')


def _confirmed(question: str) -> bool:
    return input(question).strip() == "OUI"


# --- Accounts

def show_accounts() -> None:
    accounts = Account.objects.order_by("username")
    for account in accounts:
        print(f"  - {account.name}, {account.get_role_display()}{'' if account.is_active else ' (fermé)'}")
    if not accounts:
        print("Aucun compte. Créez d'abord celui d'un administrateur.")


def create_account() -> None:
    name = input("Nom de la personne : ")
    account = service.create(name, _new_pin(), _ask_role(), by=SERVER)
    print(f"Compte créé : {account.name}, {account.get_role_display()}")


def change_pin() -> None:
    account = _ask_account()
    service.change_pin(account, _new_pin(), by=SERVER)
    print(f"Code PIN changé : {account.name}")


def change_role() -> None:
    account = _ask_account()
    service.change_role(account, _ask_role(), by=SERVER)
    print(f"{account.name} : {account.get_role_display()}")


def close_or_reopen() -> None:
    account = _ask_account()
    service.set_active(account, not account.is_active, by=SERVER)
    print(f"Compte {'rouvert' if account.is_active else 'fermé'} : {account.name}")


def show_log() -> None:
    for e in reversed(Event.objects.order_by("-at", "-pk")[:40]):
        details = ", ".join(x for x in (e.about, e.computer) if x)
        line = f"  {localtime(e.at):%d/%m/%Y %H:%M}  {e.who} : {e.get_action_display()}"
        print(f"{line} ({details})" if details else line)


# --- Backups

def show_backups(folder: Path) -> None:
    made, state = backup.last(folder), backup.state(folder)
    print(f"Dernière sauvegarde : {f'{made:%d/%m/%Y %H:%M}' if made else 'aucune pour le moment'}")
    if state.get("copy_to"):
        print(f"Copiées dans : {state['copy_to']}")
    else:
        print("ATTENTION : aucune copie sur un autre disque. Si cet ordinateur tombe en panne, tout est perdu.")
    if state.get("problem"):
        print(f"ATTENTION : {state['problem']}")
    if state.get("to_clean"):
        print(f"ATTENTION : {state['to_clean']} sauvegardes ou dossiers contiennent encore des examens supprimés. "
              "Branchez le disque des copies : ils seront nettoyés à la prochaine sauvegarde.")


def backup_settings(folder: Path, postgres_port: int) -> None:
    print(f"Code de sauvegarde : {backup.code(folder)}")
    print("Notez-le et gardez-le ailleurs que sur cet ordinateur : sans lui, aucune sauvegarde ne peut être "
          "restaurée.\n")
    target = _ask_path("Dossier sur un autre disque où copier les sauvegardes (vide : ne rien changer) : ")
    if target:
        backup.copy_to(folder, target)
    file = backup.create(folder, postgres_port)
    print(f"Sauvegarde faite : {file}")
    show_backups(folder)


def restore_backup(folder: Path, postgres_port: int) -> bool:
    """True when done: the server then starts again."""
    for existing in backup.existing(folder)[:5]:
        print(f"  {existing}")
    file = _ask_path("Fichier de sauvegarde (chemin complet) : ")
    backup_code = input("Code de sauvegarde : ")
    if not _confirmed("Les comptes et le journal actuels seront remplacés. Tapez OUI pour continuer : "):
        print("Rien n'a été changé.")
        return False
    connections.close_all()
    backup.restore(folder, postgres_port, Path(file), backup_code)
    print("Sauvegarde restaurée. Le serveur redémarre : attendez deux minutes avant de rouvrir ce programme.")
    return True


# --- Updates

def update() -> bool:
    """True when the installer of a new version was started: this menu must then close."""
    if updates.state("server")["available"] is None and not _model_to_allow() and not _bring_updates():
        return False
    _allow_model()
    available = updates.state("server")["available"]
    if available is None:
        return False
    print(f"Version {available['version']} (installée : {version()}). {available['notes']}")
    if available["release_notes"] and available["version"] != version() and not updates.state("server")["approved"]:
        print(f"\n{release_notes.as_text(available['release_notes'])}\n")
    if not _update_allowed():
        return False
    if available["version"] == version():
        print("Ce serveur est à jour. Les postes la proposent à la prochaine connexion.")
        return False
    if not _update_received():
        return False
    if not _confirmed("Installer maintenant sur ce serveur ? Une sauvegarde est faite avant. Tapez OUI : "):
        return False
    subprocess.Popen([str(updates.installer("server"))])
    return True


def _bring_updates() -> bool:
    print(f"Version installée : {version()}. Aucune mise à jour connue.")
    target = _ask_path("Dossier d'une clé USB de l'équipe TALA (vide : retour) : ")
    if not target:
        return False
    _copy_updates(target)
    return True


def _copy_updates(target: str) -> list[str]:
    """What was copied, by system."""
    everything = []
    for manifest, copied in updates.import_from(Path(target)):
        if manifest.kind is MODEL:
            print(f"Modèle {manifest.version} {'copié' if copied else 'annoncé, mais son fichier manque'}.")
        else:
            print(f"Version {manifest.version} copiée pour : {', '.join(copied) or 'aucun ordinateur'}.")
        everything += copied
    return everything


def _model_to_allow() -> dict | None:
    state = updates.state("model")
    return state if state["available"] and not state["approved"] else None


def _allow_model() -> None:
    state = _model_to_allow()
    if state is None:
        return
    new, figures = state["available"], state["evaluation"]
    print(f"Nouveau modèle d'analyse : {new['version']}. {new['notes']}")
    print(f"Mesuré sur {figures['breasts']} seins ({figures['patients']}) : il signale "
          f"{figures['sensitivity']:.0%} des cancers, et {1 - figures['specificity']:.0%} des autres seins à tort.")
    if not figures["african_patients"]:
        print("Il n'a jamais été vérifié sur des patientes africaines.")
    study = central.current_study()
    if study:
        print(f"L'étude « {study['name']} » est en cours : le modèle ne peut pas changer avant qu'elle soit close.\n")
        return
    print("Autorisé, il sera utilisé sur chaque poste à partir de son prochain démarrage.")
    if _confirmed("Tapez OUI pour l'autoriser : "):
        updates.approve(SERVER, kind=MODEL)
    print()


def _update_allowed() -> bool:
    if updates.state("server")["approved"]:
        return True
    print("Autorisée, elle pourra être installée sur ce serveur et sur chaque poste. Rien ne s'installe tout seul.")
    if not _confirmed("Tapez OUI pour l'autoriser : "):
        return False
    updates.approve(SERVER)
    return True


def _update_received() -> bool:
    state = updates.state("server")
    if state["ready"]:
        return True
    print(f"Téléchargement : {state['progress']:.0%}. {state['problem']}")
    print("Revenez plus tard, ou utilisez une clé USB.")
    target = _ask_path("Dossier de la clé USB (vide : retour) : ")
    return bool(target) and "server" in _copy_updates(target)
