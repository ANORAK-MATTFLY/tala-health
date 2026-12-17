"""One request to the hospital server, over HTTPS. It is recognised by its code before anything is sent."""
from __future__ import annotations

import json
import logging
import ssl
from http.client import HTTPException, HTTPSConnection
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings

from tala.hospital_link import versions
from tala.hospital_link.errors import HospitalServerProblem
from tala.shared.server_code import code_of, normalise

DEFAULT_PORT = 8443
CONNECT_SECONDS = 5  # then the accounts known here are used
ANSWER_SECONDS = 20
UNREACHABLE = (OSError, HTTPException, ValueError)
log = logging.getLogger("tala")


def ask(method: str, path: str, data: object = None, token: str = "") -> tuple[int, Any]:
    """HTTP status and JSON body of the answer."""
    status, content = call(method, path, data, token)
    return status, json.loads(content) if content else None


def call(method: str, path: str, data: object = None, token: str = "") -> tuple[int, bytes]:
    address = urlsplit(f"//{settings.HOSPITAL_SERVER}")
    # The usual checks need a certificate from an authority. Ours is checked by its code, before anything is sent.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    connection = HTTPSConnection(address.hostname or "", address.port or DEFAULT_PORT, timeout=CONNECT_SECONDS,
                                 context=context)
    try:
        connection.connect()
        connection.sock.settimeout(ANSWER_SECONDS)
        if code_of(connection.sock.getpeercert(binary_form=True)) != normalise(settings.HOSPITAL_SERVER_CODE):
            log.error("Another server answers at the address of the hospital server")
            raise HospitalServerProblem(
                "Le serveur qui répond n'est pas celui de l'hôpital : son code est différent. Contactez "
                "l'administrateur du serveur TALA.")
        headers = {"Content-Type": "application/json", **versions.headers()}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        connection.request(method, path, None if data is None else json.dumps(data), headers)
        response = connection.getresponse()
        versions.check_server(response.headers)  # before reading what could be misunderstood
        return response.status, response.read()
    finally:
        connection.close()
