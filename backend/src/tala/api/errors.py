"""Every error has one shape, `{"detail": {"message": ...}}`, with a message in French for the user.

`files` adds why each file was refused; `labels_needed` lists the images to name before sending them again.
"""
from __future__ import annotations

from django.core.exceptions import DisallowedHost
from django.http import JsonResponse
from rest_framework.exceptions import (
    AuthenticationFailed,
    MethodNotAllowed,
    NotAuthenticated,
    ParseError,
    Throttled,
    UnsupportedMediaType,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler

from tala.api import presenters
from tala.breast.domain.errors import LabelsNeeded, NothingToAnalyse, TooManyImages, UnknownDemoCase


class TooLarge(Exception):
    pass


class WrongCredentials(Exception):
    pass


class Unavailable(Exception):
    """The analysis queue gave no result."""


class TooManyAttempts(Exception):
    """Said by the hospital server; our own limit raises Throttled."""


class HospitalServerProblem(Exception):
    """The hospital server cannot check a login."""


STATUS = {LabelsNeeded: 422, TooManyImages: 422, NothingToAnalyse: 422, UnknownDemoCase: 404, TooLarge: 413,
          WrongCredentials: 401, Unavailable: 503, TooManyAttempts: 429, HospitalServerProblem: 503}
SERVER_ERROR = {"detail": {"message": "Erreur du serveur. Réessayez."}}
FRAMEWORK_MESSAGES = {
    NotAuthenticated: "Connectez-vous pour continuer.",
    AuthenticationFailed: "Votre session a expiré. Reconnectez-vous.",
    Throttled: "Trop de tentatives de connexion. Réessayez dans une minute.",
    ValidationError: "Indiquez le nom de l'hôpital et le code PIN.",
    MethodNotAllowed: "Méthode non autorisée.",
    ParseError: "Requête illisible.",
    UnsupportedMediaType: "Format de requête non pris en charge.",
}


def answer(exc: Exception) -> tuple[int, dict] | None:
    """HTTP status and body for one of our own errors; None for any other."""
    if type(exc) not in STATUS:
        return None
    detail: dict = {"message": str(exc)}
    if isinstance(exc, NothingToAnalyse):
        detail["files"] = [{"name": n, "problem": p} for n, p in exc.problems]
    if isinstance(exc, LabelsNeeded):
        detail["labels_needed"] = [presenters.image_to_label(i, m) for i, m in exc.images]
    return STATUS[type(exc)], {"detail": detail}


def handle(exc: Exception, context: dict) -> Response | None:
    known = answer(exc)
    if known is not None:
        status, body = known
        return Response(body, status=status)
    response = exception_handler(exc, context)
    if response is not None:
        response.data = {"detail": {"message": FRAMEWORK_MESSAGES.get(type(exc), "Requête refusée.")}}
    return response


def bad_request(request, exception) -> JsonResponse:
    message = "Requête refusée."
    if isinstance(exception, DisallowedHost):
        message = "Ce serveur n'accepte pas cette adresse. Ajoutez-la à TALA_ALLOWED_HOSTS sur le serveur."
    return JsonResponse({"detail": {"message": message}}, status=400)


def not_found(request, exception) -> JsonResponse:
    return JsonResponse({"detail": {"message": "Adresse inconnue."}}, status=404)


def server_error(request) -> JsonResponse:
    return JsonResponse(SERVER_ERROR, status=500)
