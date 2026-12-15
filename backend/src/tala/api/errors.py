"""Every error has one shape, `{"detail": {"message": ..., "files": [...]}}`, with a message in French for the user."""
from __future__ import annotations

from django.core.exceptions import DisallowedHost
from django.http import JsonResponse
from rest_framework.exceptions import MethodNotAllowed, ParseError, UnsupportedMediaType
from rest_framework.response import Response
from rest_framework.views import exception_handler

from tala.breast.domain.errors import NothingToAnalyse, TooManyImages, UnknownDemoCase


class TooLarge(Exception):
    pass


STATUS = {TooManyImages: 422, NothingToAnalyse: 422, UnknownDemoCase: 404, TooLarge: 413}
FRAMEWORK_MESSAGES = {
    MethodNotAllowed: "Méthode non autorisée.",
    ParseError: "Requête illisible.",
    UnsupportedMediaType: "Format de requête non pris en charge.",
}


def handle(exc: Exception, context: dict) -> Response | None:
    if type(exc) in STATUS:
        detail: dict = {"message": str(exc)}
        if isinstance(exc, NothingToAnalyse):
            detail["files"] = [{"name": n, "problem": p} for n, p in exc.problems]
        return Response({"detail": detail}, status=STATUS[type(exc)])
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
    return JsonResponse({"detail": {"message": "Erreur du serveur. Réessayez."}}, status=500)
