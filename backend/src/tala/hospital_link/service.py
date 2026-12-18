"""From the server inside the desktop app to the hospital server (tala.hospital_server), which holds the accounts.

The images are still analysed on this computer and never sent. An account that has signed in here once can do so again
while the hospital server cannot be reached: this computer keeps a copy of it, with its PIN hashed like any other.
"""
from __future__ import annotations

import logging
from collections.abc import Iterator
from http.client import HTTPException

from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.response import Response

from tala.accounts import service
from tala.accounts.models import Account, Session
from tala.central import service as central
from tala.hospital_link import connection
from tala.hospital_link.connection import UNREACHABLE
from tala.hospital_link.errors import HospitalServerProblem, IncompatibleVersions
from tala.updates.store import Source

# Shown until the next login. An account closed or a PIN changed on the server meanwhile is not known here.
WITHOUT_SERVER = (
    "Le serveur de l'hôpital ne répond pas : vous travaillez sans lui. Vous pouvez analyser des images comme "
    "d'habitude. Les changements récents de comptes et de codes PIN ne sont pas connus sur cet ordinateur. Quand le "
    "serveur répondra, déconnectez-vous puis reconnectez-vous.")
log = logging.getLogger("tala")


class Logins:
    """The login this computer has on the hospital server, for each session here. In memory only: the app signs out when
    its server stops. There is none after signing in without the hospital server."""

    def __init__(self) -> None:
        self._tokens: dict[int, str] = {}

    def keep(self, session_id: int, token: str) -> None:
        self._tokens[session_id] = token

    def of(self, session_id: int) -> str | None:
        return self._tokens.get(session_id)

    def forget(self, session_id: int) -> str | None:
        """In one step, as several threads use this."""
        return self._tokens.pop(session_id, None)

    def all(self) -> list[tuple[int, str]]:
        """Session and token of anyone signed in here, the latest last."""
        return list(self._tokens.items())


logins = Logins()


def sign_in(name: str, pin: str) -> tuple[Account, str, str]:
    """Once the hospital server has accepted the login: this computer's copy of the account, a token for the app, and a
    warning for the user ("" for none)."""
    try:
        status, body = connection.ask("POST", "/api/auth/login", {"name": name, "password": pin})
    except UNREACHABLE as exc:
        log.warning("The hospital server does not answer: %r", exc)
        return *_sign_in_without_it(name, pin, HospitalServerProblem(
            "Le serveur de l'hôpital ne répond pas. En attendant, seul un compte déjà utilisé sur cet ordinateur "
            "peut se connecter, avec son code PIN habituel.")), WITHOUT_SERVER
    except IncompatibleVersions as exc:  # the work goes on, as when the server is down, but someone must act
        log.error("%s", exc)
        return *_sign_in_without_it(name, pin, exc), str(exc)
    if status == 200:
        account = _remember(body["account"], pin)
        token = Session.open(account)
        logins.keep(Session.find(token).pk, body["token"])
        central.send_soon()  # what waited for a login
        return account, token, ""
    if status == 401:
        known = _account_here(name)
        if known is not None and known.check_password(pin):  # its PIN was changed or it was closed, on the server
            known.delete()
        raise service.WrongPin(_message(body))
    if status == 429:
        raise service.Locked(_message(body))
    log.error("The hospital server answered %s", status)
    raise HospitalServerProblem("Le serveur de l'hôpital a rencontré une erreur. Réessayez.")


def register(name: str, pin: str) -> tuple[Account, str]:
    """The hospital server creates the account, as it holds them all, then signs in there and here."""
    try:
        status, body = connection.ask("POST", "/api/auth/register", {"name": name, "password": pin})
    except UNREACHABLE as exc:
        log.warning("The hospital server does not answer: %r", exc)
        raise HospitalServerProblem("Le serveur de l'hôpital ne répond pas : impossible de créer un compte "
                                    "maintenant. Réessayez plus tard.") from exc
    if status == 404:  # a server older than this computer
        raise HospitalServerProblem("Le serveur de l'hôpital ne permet pas encore de créer son propre compte. "
                                    "Demandez à un administrateur de le mettre à jour, ou de créer votre compte.")
    if status != 200:
        raise service.Refused(_message(body)) if status < 500 else HospitalServerProblem(
            "Le serveur de l'hôpital a rencontré une erreur. Réessayez.")
    account = _remember(body["account"], pin)
    token = Session.open(account)
    logins.keep(Session.find(token).pk, body["token"])
    return account, token


def _sign_in_without_it(name: str, pin: str, why: HospitalServerProblem) -> tuple[Account, str]:
    if _account_here(name) is None:
        raise why
    account = service.sign_in(name, pin)
    return account, Session.open(account)


def sign_out(session: Session) -> None:
    token = logins.forget(session.pk)
    if token is not None:
        try:
            connection.ask("POST", "/api/auth/logout", token=token)
        except (*UNREACHABLE, HospitalServerProblem) as exc:  # this login ends there by itself within 12 hours
            log.warning("Not signed out of the hospital server: %r", exc)
    service.sign_out(session)


def forward(session: Session, request: Request) -> Response:
    """The hospital server's answer to this request, made with the login of the person who is signed in here."""
    return ask(session, request.method, request.path, request.data or None)


def relay(items: list[dict]) -> bool:
    """Gives the hospital server what is for TALA Central, with the login of anyone signed in. False: try later."""
    for session_id, token in logins.all():
        try:
            status, _ = connection.ask("POST", "/api/central/items", items, token)
        except (*UNREACHABLE, HospitalServerProblem) as exc:
            log.warning("Nothing given to the hospital server: %r", exc)
            return False
        if status == 204:
            return True
        if status == 401:
            logins.forget(session_id)
            continue
        log.error("The hospital server refused what is for TALA Central: %s", status)
        return 400 <= status < 500  # for good: leave it out, so that the rest can go
    return False


def change_own_pin(session: Session, current: str, new: str) -> Response:
    response = ask(session, "POST", "/api/auth/pin", {"current": current, "new": new})
    if response.status_code == 204:
        service.change_pin(session.account, new, session.account.name, keep_session=session)
    return response


def ask(session: Session, method: str, path: str, data: object = None) -> Response:
    """The hospital server's answer, with the login of the person who is signed in here."""
    token = logins.of(session.pk)
    if token is None:
        raise HospitalServerProblem("Vous vous êtes connecté sans le serveur de l'hôpital. Quand il répondra, "
                                    "déconnectez-vous puis reconnectez-vous pour le faire.")
    try:
        status, body = connection.ask(method, path, data, token)
    except UNREACHABLE as exc:
        raise HospitalServerProblem("Le serveur de l'hôpital ne répond pas. Réessayez plus tard.") from exc
    if status == 401:  # the account was closed, its PIN changed, or the login is too old
        logins.forget(session.pk)
        session.delete()
        raise AuthenticationFailed
    return Response(body, status=status)


def _account_here(name: str) -> Account | None:
    return Account.objects.filter(username=Account.username_for(name)).first()


def _remember(signed_in: dict, pin: str) -> Account:
    account = _account_here(signed_in["name"]) or Account(username=Account.username_for(signed_in["name"]))
    account.name, account.role = signed_in["name"], signed_in["role"]
    account.failed_logins, account.locked_until = 0, None
    if not account.pk or not account.check_password(pin):
        account.set_password(pin)
    account.save()
    return account


def _message(body: object) -> str:
    return body["detail"]["message"]


def update_source(system: str, version: str, size: int) -> Source:
    """An installer, piece by piece from the hospital server, with the login of anyone signed in."""
    def read(start: int) -> Iterator[bytes]:
        while start < size:
            signed_in = logins.all()
            if not signed_in:
                raise ConnectionError("nobody is signed in on the hospital server")
            token = signed_in[-1][1]
            try:
                status, piece = connection.call(
                    "GET", f"/api/updates/piece?system={system}&version={version}&from={start}", token=token)
            except (HTTPException, HospitalServerProblem) as exc:
                raise ConnectionError(str(exc)) from exc
            if status != 200 or not piece:
                raise ConnectionError(f"the hospital server answered {status}")
            start += len(piece)
            yield piece

    return read
