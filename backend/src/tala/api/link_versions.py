"""Do this computer and its hospital server understand each other? They are updated separately.

Each says which LINK it speaks, and the oldest one it still understands. Versions of the app are only for the message:
most updates do not change the link, and 1.2.0 works with 1.3.0.

Change LINK when a computer and a server of the previous version would no longer understand each other: a request, an
answer or its meaning changes. Adding an optional field does not count. Raise OLDEST too, unless this version still
understands the previous link, which is better: a hospital cannot update all its computers at the same moment.
"""
from __future__ import annotations

from collections.abc import Mapping

from django.http import HttpRequest, HttpResponse, JsonResponse

from tala.api.errors import HospitalServerProblem
from tala.shared.config import version

LINK = 1
OLDEST = 1
UNSAID = "1"  # what version 1.1.0 speaks: the first one with a hospital server, which does not say it


class IncompatibleVersions(HospitalServerProblem):
    pass


def headers() -> dict[str, str]:
    """Sent with every request and every answer between the two."""
    return {"X-Tala-Link": str(LINK), "X-Tala-Oldest-Link": str(OLDEST), "X-Tala-Version": version()}


def _number(text: str) -> int:
    """0, which is always too old, for anything that is not a number."""
    return int(text) if text.isascii() and text.isdigit() and len(text) < 6 else 0


def check_server(answer: Mapping[str, str]) -> None:
    """On a computer, with the headers of the server's answer."""
    theirs = answer.get("X-Tala-Version") or "1.1.0"
    if _number(answer.get("X-Tala-Link", UNSAID)) < OLDEST:
        raise IncompatibleVersions(
            f"Le serveur de l'hôpital (version {theirs}) est trop ancien pour TALA Health {version()}, installé sur "
            "cet ordinateur. Demandez à un administrateur de mettre à jour le serveur.")
    if _number(answer.get("X-Tala-Oldest-Link", UNSAID)) > LINK:
        raise IncompatibleVersions(
            f"TALA Health {version()}, installé sur cet ordinateur, est trop ancien pour le serveur de l'hôpital "
            f"(version {theirs}). Demandez à un administrateur de mettre à jour cet ordinateur.")


def refuse_old_computers(get_response):
    """On the hospital server (middleware): what an old computer sends could be misunderstood, so it is not read. The
    app's connection test, which says nothing about its version, only reads /api/health."""
    def middleware(request: HttpRequest) -> HttpResponse:
        if request.path != "/api/health" and _number(request.headers.get("X-Tala-Link", UNSAID)) < OLDEST:
            response: HttpResponse = JsonResponse({"detail": {"message": (
                "TALA Health est trop ancien sur cet ordinateur pour le serveur de l'hôpital. Demandez à un "
                "administrateur de le mettre à jour.")}}, status=426)
        else:
            response = get_response(request)
        for name, value in headers().items():
            response[name] = value
        return response

    return middleware
