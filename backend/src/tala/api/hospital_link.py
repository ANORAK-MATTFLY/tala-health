"""From the server inside the desktop app to the hospital server (hospital_server.py), which holds the accounts.

The images are still analysed on this computer and never sent. An account that has signed in here once can do so again
while the hospital server cannot be reached: this computer keeps a copy of it, with its PIN hashed like any other.
"""
from __future__ import annotations

import json
import logging
import ssl
from collections.abc import Iterator
from http.client import HTTPException, HTTPSConnection
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.response import Response

from tala.accounts import service
from tala.accounts.models import Account, Session
from tala.api import link_versions
from tala.api.errors import HospitalServerProblem
from tala.api.link_versions import IncompatibleVersions
from tala.central import service as central
from tala.shared.server_code import code_of, normalise
from tala.updates.store import Source

DEFAULT_PORT = 8443
CONNECT_SECONDS = 5  # then the accounts known here are used
ANSWER_SECONDS = 20
# Shown until the next login. An account closed or a PIN changed on the server meanwhile is not known here.
WITHOUT_SERVER = (
    "Le serveur de l'hôpital ne répond pas : vous travaillez sans lui. Vous pouvez analyser des images comme "
    "d'habitude. Les changements récents de comptes et de codes PIN ne sont pas connus sur cet ordinateur. Quand le "
    "serveur répondra, déconnectez-vous puis reconnectez-vous.")
UNREACHABLE = (OSError, HTTPException, ValueError)
log = logging.getLogger("tala")


# The login this computer has on the hospital server, for each session here. In memory only: the app signs out when its
# server stops. None after signing in without the hospital server.
_tokens: dict[int, str] = {}


def sign_in(name: str, pin: str) -> tuple[Account, str, str]:
    """Once the hospital server has accepted the login: this computer's copy of the account, a token for the app, and a
    warning for the user ("" for none)."""
    try:
        status, body = _ask("POST", "/api/auth/login", {"name": name, "password": pin})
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
        _tokens[Session.find(token).pk] = body["token"]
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


def _sign_in_without_it(name: str, pin: str, why: HospitalServerProblem) -> tuple[Account, str]:
    if _account_here(name) is None:
        raise why
    account = service.sign_in(name, pin)
    return account, Session.open(account)


def sign_out(session: Session) -> None:
    token = _tokens.pop(session.pk, None)
    if token is not None:
        try:
            _ask("POST", "/api/auth/logout", token=token)
        except (*UNREACHABLE, HospitalServerProblem) as exc:  # this login ends there by itself within 12 hours
            log.warning("Not signed out of the hospital server: %r", exc)
    service.sign_out(session)


def forward(session: Session, request: Request) -> Response:
    """The hospital server's answer to this request, made with the login of the person who is signed in here."""
    return ask(session, request.method, request.path, request.data or None)


def ask(session: Session, method: str, path: str, data: object = None) -> Response:
    return _answer(session, method, path, data)


def relay(items: list[dict]) -> bool:
    """Gives the hospital server what is for TALA Central, with the login of anyone signed in. False: try later."""
    for pk, token in list(_tokens.items()):
        try:
            status, _ = _ask("POST", "/api/central/items", items, token)
        except (*UNREACHABLE, HospitalServerProblem) as exc:
            log.warning("Nothing given to the hospital server: %r", exc)
            return False
        if status == 204:
            return True
        if status == 401:
            _tokens.pop(pk, None)
            continue
        log.error("The hospital server refused what is for TALA Central: %s", status)
        return 400 <= status < 500  # for good: leave it out, so that the rest can go
    return False


def change_own_pin(session: Session, current: str, new: str) -> Response:
    response = _answer(session, "POST", "/api/auth/pin", {"current": current, "new": new})
    if response.status_code == 204:
        service.change_pin(session.account, new, session.account.name, keep_session=session)
    return response


def _answer(session: Session, method: str, path: str, data: object = None) -> Response:
    token = _tokens.get(session.pk)
    if token is None:
        raise HospitalServerProblem("Vous vous êtes connecté sans le serveur de l'hôpital. Quand il répondra, "
                                    "déconnectez-vous puis reconnectez-vous pour le faire.")
    try:
        status, body = _ask(method, path, data, token)
    except UNREACHABLE as exc:
        raise HospitalServerProblem("Le serveur de l'hôpital ne répond pas. Réessayez plus tard.") from exc
    if status == 401:  # the account was closed, its PIN changed, or the login is too old
        _tokens.pop(session.pk, None)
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
            token = next(reversed(_tokens.values()), None)
            if token is None:
                raise ConnectionError("nobody is signed in on the hospital server")
            try:
                status, piece = _call(
                    "GET", f"/api/updates/piece?system={system}&version={version}&from={start}", None, token)
            except (HTTPException, HospitalServerProblem) as exc:
                raise ConnectionError(str(exc)) from exc
            if status != 200 or not piece:
                raise ConnectionError(f"the hospital server answered {status}")
            start += len(piece)
            yield piece

    return read


def _ask(method: str, path: str, data: object = None, token: str = "") -> tuple[int, Any]:
    status, content = _call(method, path, data, token)
    return status, json.loads(content) if content else None


def _call(method: str, path: str, data: object, token: str) -> tuple[int, bytes]:
    address = urlsplit(f"//{settings.HOSPITAL_SERVER}")
    # The usual checks need a certificate from an authority. Ours is checked by its code, before anything is sent.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    connection = HTTPSConnection(address.hostname, address.port or DEFAULT_PORT, timeout=CONNECT_SECONDS,
                                 context=context)
    try:
        connection.connect()
        connection.sock.settimeout(ANSWER_SECONDS)
        if code_of(connection.sock.getpeercert(binary_form=True)) != normalise(settings.HOSPITAL_SERVER_CODE):
            log.error("Another server answers at the address of the hospital server")
            raise HospitalServerProblem(
                "Le serveur qui répond n'est pas celui de l'hôpital : son code est différent. Contactez "
                "l'administrateur du serveur TALA.")
        headers = {"Content-Type": "application/json", **link_versions.headers()}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        connection.request(method, path, None if data is None else json.dumps(data), headers)
        response = connection.getresponse()
        link_versions.check_server(response.headers)  # before reading what could be misunderstood
        return response.status, response.read()
    finally:
        connection.close()
