"""TALA Central, seen from the app: the connection, the doctor's opinion on a result, and what computers pass on."""
from __future__ import annotations

import json

from django.conf import settings
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tala.api import container, presenters
from tala.api.authentication import IsAdministrator
from tala.api.uploads import read_labels, read_uploads, refuse_too_large
from tala.central import service
from tala.hospital_link import service as hospital_link
from tala.hospital_link.errors import HospitalServerProblem
from tala.shared.log_file import tail


class Connection(serializers.Serializer):
    address = serializers.CharField(max_length=200)
    code = serializers.CharField(max_length=100)


class Choice(serializers.Serializer):
    images_accepted = serializers.BooleanField(required=False)
    licence = serializers.CharField(max_length=5000, required=False)


class Central(APIView):
    """Everyone sees the state, for the warnings about the licence; administrators change it. On a computer connected to
    a hospital server, it is the server's."""

    parser_classes = [JSONParser]

    def get_permissions(self):
        return [IsAuthenticated() if self.request.method == "GET" else IsAdministrator()]

    def get(self, request: Request) -> Response:
        return self._forwarded(request) or Response(service.state())

    def post(self, request: Request) -> Response:
        if forwarded := self._forwarded(request):
            return forwarded
        data = Connection(data=request.data)
        data.is_valid(raise_exception=True)
        service.connect(data.validated_data["address"], data.validated_data["code"])
        return Response(service.state())

    def patch(self, request: Request) -> Response:
        if forwarded := self._forwarded(request):
            return forwarded
        data = Choice(data=request.data)
        data.is_valid(raise_exception=True)
        if "licence" in data.validated_data:
            service.load_licence(data.validated_data["licence"])
        if "images_accepted" in data.validated_data:
            service.accept_images(data.validated_data["images_accepted"])
        return Response(service.state())

    def delete(self, request: Request) -> Response:
        if forwarded := self._forwarded(request):
            return forwarded
        service.disconnect()
        return Response(service.state())

    @staticmethod
    def _forwarded(request: Request) -> Response | None:
        return hospital_link.forward(request.auth, request) if settings.HOSPITAL_SERVER else None


class Item(serializers.Serializer):
    uid = serializers.CharField(max_length=100)
    kind = serializers.ChoiceField(["exam", "feedback", "image"])
    data = serializers.JSONField()
    content = serializers.CharField(allow_null=True, required=False)


class CentralItems(APIView):
    """Only on the hospital server: what its computers have for TALA Central."""

    parser_classes = [JSONParser]

    def post(self, request: Request) -> Response:
        if not settings.IS_HOSPITAL_SERVER:
            raise NotFound
        items = Item(data=request.data, many=True)
        items.is_valid(raise_exception=True)
        service.receive(items.validated_data)
        return Response(status=204)


class Opinion(serializers.Serializer):
    agrees = serializers.BooleanField()
    conclusion = serializers.ChoiceField(["cancer", "no_cancer", "unknown"])
    basis = serializers.ChoiceField(["biopsy", "radiologist", "none"])


class Feedback(APIView):
    """What the doctor thinks of a result: `opinions`, {"R": {...}, "L": {...}}. With `files`, which the doctor chose to
    share, anonymised copies go too: only if the hospital's administrator accepted it."""

    parser_classes = [MultiPartParser]

    def post(self, request: Request) -> Response:
        refuse_too_large(request)
        exam = serializers.RegexField("^[0-9a-f]{32}$").run_validation(request.data.get("exam"))
        try:
            opinions = json.loads(request.data.get("opinions") or "{}").items()
        except (ValueError, AttributeError) as exc:
            raise serializers.ValidationError from exc
        read = {}
        for side, opinion in opinions:
            data = Opinion(data=opinion)
            data.is_valid(raise_exception=True)
            if side not in ("L", "R"):
                raise serializers.ValidationError
            read[side] = data.validated_data
        uploads = read_uploads(request)
        if uploads and not self._images_accepted(request):
            raise service.CentralProblem("L'envoi d'images n'est pas autorisé dans votre hôpital.")
        images = self._prepare(uploads, read_labels(request)) if uploads else []
        for side, opinion in read.items():
            service.add_feedback(exam, side, **opinion)
        if images:
            service.add_images(exam, images)
        return Response({"images": len(images)})

    @staticmethod
    def _images_accepted(request: Request) -> bool:
        state = hospital_link.ask(request.auth, "GET", "/api/central").data if settings.HOSPITAL_SERVER \
            else service.state()
        return bool(state.get("connected") and state.get("images_allowed") and state.get("images_accepted"))

    @staticmethod
    def _prepare(uploads, labels) -> list[dict]:
        if settings.REDIS_URL:
            from tala.api import queue

            status, body = queue.prepare_images(uploads, labels)
            if status != 200:
                raise service.CentralProblem("Les images n'ont pas pu être préparées. Réessayez.")
            return body
        return container.prepare_images(uploads, labels)


class HelpMessage(serializers.Serializer):
    message = serializers.CharField(max_length=20_000, allow_blank=True)  # the service says what is wrong
    include_logs = serializers.BooleanField(default=False)
    logs = serializers.CharField(max_length=200_000, required=False, allow_blank=True, trim_whitespace=False)


class Help(APIView):
    """Administrators ask the TALA team for help, and read its answers (#39). On a computer connected to a hospital
    server, the request is kept by that server, with this computer's log: it is where the app had the problem."""

    permission_classes = [IsAdministrator]
    parser_classes = [JSONParser]

    def get(self, request: Request) -> Response:
        if settings.HOSPITAL_SERVER:
            return self._ask(request, "GET")
        return Response([presenters.help_request(r) for r in service.help_requests()])

    def post(self, request: Request) -> Response:
        data = HelpMessage(data=request.data)
        data.is_valid(raise_exception=True)
        given = data.validated_data
        logs = given.get("logs", "") if settings.IS_HOSPITAL_SERVER else ""  # a computer's, passed on
        if given["include_logs"] and not logs:
            logs = tail(settings.LOG_FILE, service.MAX_LOGS)
        if settings.HOSPITAL_SERVER:
            return self._ask(request, "POST", {"message": given["message"], "logs": logs})
        created = service.ask_for_help(request.user.name, given["message"], logs)
        return Response(presenters.help_request(created), status=201)

    @staticmethod
    def _ask(request: Request, method: str, data: dict | None = None) -> Response:
        answer = hospital_link.ask(request.auth, method, "/api/help", data)
        if answer.status_code == 404:  # a hospital server older than this computer
            raise HospitalServerProblem("Le serveur de l'hôpital est trop ancien pour transmettre une demande d'aide. "
                                        "Demandez à un administrateur de le mettre à jour.")
        return answer

