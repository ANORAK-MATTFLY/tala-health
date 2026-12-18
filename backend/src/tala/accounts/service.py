"""The rules on accounts, the same from the app, the hospital server's menu and the command line.

Each change leaves a line in the log. `by` is who makes it: an account's name, or SERVER for someone at the server.
Errors carry a message in French for the user.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.utils import timezone

from tala.accounts.models import Account, Event, Role, Session

SERVER = "Serveur"
Action = Event.Action

# A PIN has only 10,000 possibilities. With these, trying them all on an account takes three weeks.
ATTEMPTS = 5
LOCK = timedelta(minutes=15)


class Refused(Exception):
    """What was asked is not possible."""


class WrongPin(Exception):
    """Unknown account, closed account or wrong PIN: the answer does not say which."""


class Locked(Exception):
    """Too many wrong PINs."""


def record(action: Action, who: str, about: str = "", computer: str = "") -> None:
    local = computer in ("127.0.0.1", "::1")
    Event.objects.create(action=action, who=who[:200], about=about[:250], computer="" if local else computer)


def sign_in(name: str, pin: str, computer: str = "") -> Account:
    account = Account.objects.filter(username=Account.username_for(name)).first()
    if account is None:
        make_password(pin)  # as slow as for a real account
        record(Action.REFUSED, name.strip(), computer=computer)
        raise WrongPin("Nom ou code PIN incorrect.")
    check_pin(account, pin, computer)
    record(Action.SIGNED_IN, account.name, computer=computer)
    return account


def check_pin(account: Account, pin: str, computer: str = "") -> None:
    """Raises unless this is the PIN of an open account; counts the wrong ones."""
    with transaction.atomic():  # the errors are raised after it, or the count would be undone
        current = Account.objects.select_for_update().get(pk=account.pk)
        now = timezone.now()
        locked = current.locked_until is not None and current.locked_until > now
        right = not locked and current.check_password(pin) and current.is_active
        if right:
            current.failed_logins, current.locked_until = 0, None
        elif not locked:
            record(Action.REFUSED, current.name, computer=computer)
            current.failed_logins += 1
            if current.failed_logins >= ATTEMPTS:
                locked, current.failed_logins, current.locked_until = True, 0, now + LOCK
                record(Action.LOCKED, current.name, computer=computer)
        current.save(update_fields=["failed_logins", "locked_until"])
    if locked:
        raise Locked("Trop de codes PIN incorrects : ce compte est bloqué 15 minutes. Un administrateur peut le "
                     "débloquer en lui donnant un nouveau code PIN.")
    if not right:
        raise WrongPin("Nom ou code PIN incorrect.")


def sign_out(session: Session, computer: str = "") -> None:
    record(Action.SIGNED_OUT, session.account.name, computer=computer)
    session.delete()


def create(name: str, pin: str, role: str, by: str, computer: str = "") -> Account:
    name = " ".join(name.split())
    username = Account.username_for(name)
    if not username or len(name) > 200 or len(username) > 200:
        raise Refused("Ce nom ne convient pas : il faut au moins une lettre ou un chiffre, et 200 caractères au plus.")
    _check_new_pin(pin)
    _check_role(role)
    if Account.objects.filter(username=username).exists():
        raise Refused("Un compte a déjà ce nom. Ajoutez un prénom ou le service, par exemple.")
    account = Account(username=username, name=name, role=role)
    account.set_password(pin)
    with transaction.atomic():
        account.save()
        record(Action.CREATED, by, f"{name}, {account.get_role_display()}", computer)
    return account


NO_LICENCE = ("Votre hôpital n'a pas de licence TALA Health en cours : il n'est pas possible de créer son propre "
              "compte. Demandez à un administrateur de TALA Health de le créer pour vous.")


def register(name: str, pin: str, licensed: Callable[[], bool], computer: str = "") -> Account:
    """Someone creates their own account. The very first one is an administrator, who can then make others; after it,
    only a hospital with a licence lets anyone in, as a doctor."""
    with transaction.atomic():
        if connection.vendor == "postgresql":  # two people at the same moment: only one may become the first
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(4826)")
        first = not Account.objects.exists()
        if not first and not licensed():
            raise Refused(NO_LICENCE)
        return create(name, pin, Role.ADMINISTRATOR if first else Role.DOCTOR, by=" ".join(name.split()),
                      computer=computer)


def change_pin(account: Account, pin: str, by: str, computer: str = "", keep_session: Session | None = None) -> None:
    """Also unlocks the account. Its open sessions end, except `keep_session`."""
    _check_new_pin(pin)
    account.set_password(pin)
    account.failed_logins, account.locked_until = 0, None
    with transaction.atomic():
        account.save(update_fields=["password", "failed_logins", "locked_until"], keep_session=keep_session)
        record(Action.PIN_CHANGED, by, account.name, computer)


def change_role(account: Account, role: str, by: str, computer: str = "") -> None:
    _check_role(role)
    if role == account.role:
        return
    with transaction.atomic():
        if role != Role.ADMINISTRATOR:
            _keep_an_administrator(account)
        account.role = role
        account.save(update_fields=["role"])
        record(Action.ROLE_CHANGED, by, f"{account.name} : {account.get_role_display()}", computer)


def set_active(account: Account, active: bool, by: str, computer: str = "") -> None:
    if active == account.is_active:
        return
    with transaction.atomic():
        if not active:
            _keep_an_administrator(account)
        account.is_active = active
        account.save(update_fields=["is_active"])
        if not active:
            account.sessions.all().delete()
        record(Action.REOPENED if active else Action.CLOSED, by, account.name, computer)


def _keep_an_administrator(leaving: Account) -> None:
    administrators = Account.objects.select_for_update().filter(role=Role.ADMINISTRATOR, is_active=True)
    if {a.pk for a in administrators} == {leaving.pk}:
        raise Refused("C'est le seul administrateur : donnez d'abord ce rôle à un autre compte.")


def _check_new_pin(pin: str) -> None:
    try:
        validate_password(pin)
    except ValidationError as exc:
        raise Refused("Le code PIN doit avoir exactement 4 chiffres.") from exc


def _check_role(role: str) -> None:
    if role not in Role.values:
        raise Refused("Ce rôle n'existe pas.")
