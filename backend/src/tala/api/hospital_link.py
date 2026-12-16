"""From the server inside the desktop app to the hospital server (hospital_server.py), which holds the accounts.

The images are still analysed on this computer and never sent. An account that has signed in here once can do so again
while the hospital server cannot be reached: this computer keeps a copy of it, with its PIN hashed like any other.
"""
from __future__ import annotations

import json
import logging
import ssl
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import authenticate

from tala.accounts.models import Hospital
from tala.api.errors import HospitalServerProblem, TooManyAttempts, WrongCredentials
from tala.shared.server_code import code_of, normalise

DEFAULT_PORT = 8443
CONNECT_SECONDS = 5  # then the accounts known here are used
ANSWER_SECONDS = 20
log = logging.getLogger("tala")


def sign_in(name: str, pin: str) -> Hospital:
    """This computer's copy of the account, once the hospital server has accepted it. Otherwise, raises an error."""
    try:
        status, body = _ask(name, pin)
    except (OSError, HTTPException, ValueError) as exc:
        log.warning("The hospital server does not answer: %r", exc)
        known = _known_here(name, pin)
        if known is None:
            raise HospitalServerProblem(
                "Le serveur de l'hôpital ne répond pas. En attendant, seul un compte déjà utilisé sur cet ordinateur "
                "peut se connecter, avec son code PIN habituel.") from exc
        return known
    if status == 200:
        return _remember(body["hospital"]["name"], pin)
    if status == 401:
        known = _known_here(name, pin)
        if known is not None:  # its PIN was changed or it was closed, on the server
            known.delete()
        raise WrongCredentials("Nom de l'hôpital ou code PIN incorrect.")
    if status == 429:
        raise TooManyAttempts("Trop de tentatives de connexion. Réessayez dans une minute.")
    log.error("The hospital server answered %s", status)
    raise HospitalServerProblem("Le serveur de l'hôpital a rencontré une erreur. Réessayez.")


def _known_here(name: str, pin: str) -> Hospital | None:
    return authenticate(username=Hospital.username_for(name), password=pin)


def _remember(name: str, pin: str) -> Hospital:
    hospital = Hospital.objects.filter(username=Hospital.username_for(name)).first()
    if hospital is None:
        return Hospital.objects.create_hospital(name, pin)
    if not hospital.check_password(pin):
        hospital.set_password(pin)
    hospital.name = name
    hospital.save()
    return hospital


def _ask(name: str, pin: str) -> tuple[int, dict]:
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
        connection.request("POST", "/api/auth/login", json.dumps({"name": name, "password": pin}),
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()
