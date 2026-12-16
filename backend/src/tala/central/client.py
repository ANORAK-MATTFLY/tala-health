"""Calls to TALA Central: always started from the hospital, over HTTPS with the usual certificates."""
from __future__ import annotations

import json
import ssl
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from typing import Any
from urllib.parse import urlencode, urlsplit

TIMEOUT_SECONDS = 60  # slow connections
UNREACHABLE = (OSError, HTTPException, ValueError)
LOCAL = ("localhost", "127.0.0.1")


def normalise(address: str) -> str:
    """"central.tala.cd" -> "https://central.tala.cd", or ValueError. HTTP is for a server on this computer only."""
    text = address.strip().rstrip("/")
    parts = urlsplit(text if "://" in text else f"https://{text}")
    if not parts.hostname or parts.path or parts.query or parts.username:
        raise ValueError(address)
    if parts.scheme != "https" and not (parts.scheme == "http" and parts.hostname in LOCAL):
        raise ValueError(address)
    return f"{parts.scheme}://{parts.netloc}"


def call(address: str, method: str, path: str, *, key: str = "", data: object = None, content: bytes | None = None,
         query: dict[str, str] | None = None) -> tuple[int, Any]:
    parts = urlsplit(address)
    if parts.scheme == "https":
        import certifi  # the packaged server finds no certificates on macOS

        context = ssl.create_default_context(cafile=certifi.where())
        context.load_default_certs()
        connection: HTTPConnection = HTTPSConnection(parts.hostname, parts.port, timeout=TIMEOUT_SECONDS,
                                                     context=context)
    else:
        connection = HTTPConnection(parts.hostname, parts.port, timeout=TIMEOUT_SECONDS)
    headers = {"Content-Type": "application/json" if content is None else "image/png"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        connection.request(method, path + (f"?{urlencode(query)}" if query else ""),
                           json.dumps(data) if content is None else content, headers)
        response = connection.getresponse()
        return response.status, json.loads(response.read() or b"null")
    finally:
        connection.close()
