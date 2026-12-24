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
    PermissionDenied,
    Throttled,
    UnsupportedMediaType,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler

from tala.accounts.service import Locked, Refused, WrongPin
from tala.api import presenters
from tala.breast.domain.errors import LabelsNeeded, MixedPatients, NothingToAnalyse, TooManyImages, UnknownDemoCase
from tala.central.service import CentralProblem
from tala.chest.domain.errors import ModelNotInstalled, UnsuitableScan
from tala.exams.protection import HistoryUnavailable
from tala.exams.service import OutcomeRefused, UnknownExam
from tala.hospital_link.errors import HospitalServerProblem
from tala.updates.service import UpdateProblem


class TooLarge(Exception):
    pass


class Unavailable(Exception):
    """The analysis queue gave no result."""


STATUS = {LabelsNeeded: 422, MixedPatients: 422, TooManyImages: 422, NothingToAnalyse: 422, UnknownDemoCase: 404,
          UnknownExam: 404, OutcomeRefused: 400, HistoryUnavailable: 503, TooLarge: 413, CentralProblem: 400,
          UpdateProblem: 400, Refused: 400, WrongPin: 401, Locked: 429, Unavailable: 503, HospitalServerProblem: 503,
          UnsuitableScan: 422, ModelNotInstalled: 503}
SERVER_ERROR = {"detail": {"message": "Erreur du serveur. Réessayez."}}
FRAMEWORK_MESSAGES = {
    NotAuthenticated: "Connectez-vous pour continuer.",
    AuthenticationFailed: "Votre session a expiré. Reconnectez-vous.",
    Throttled: "Trop de tentatives de connexion. Réessayez dans une minute.",
    PermissionDenied: "Seul un administrateur peut le faire.",
    ValidationError: "Indiquez le nom et le code PIN.",
    MethodNotAllowed: "Méthode non autorisée.",
    ParseError: "Requête illisible.",
    UnsupportedMediaType: "Format de requête non pris en charge.",
}


def answer(exc: Exception) -> tuple[int, dict] | None:
    """HTTP status and body for one of our own errors; None for any other."""
    status = next((STATUS[kind] for kind in type(exc).__mro__ if kind in STATUS), None)
    if status is None:
        return None
    detail: dict = {"message": str(exc)}
    if isinstance(exc, (NothingToAnalyse, UnsuitableScan)):
        detail["files"] = [{"name": n, "problem": p} for n, p in exc.problems]
    if isinstance(exc, LabelsNeeded):
        detail["labels_needed"] = [presenters.image_to_label(i, m) for i, m in exc.images]
    return status, {"detail": detail}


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
