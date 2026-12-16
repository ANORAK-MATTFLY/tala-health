"""HTTP endpoints. They only translate: the work is done by the use cases."""
from __future__ import annotations

import json

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ParseError
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tala.accounts.models import Hospital, Session
from tala.api import container, hospital_link, presenters
from tala.api.authentication import LoginThrottle
from tala.api.errors import TooLarge, WrongCredentials
from tala.breast.domain.errors import NothingToAnalyse
from tala.breast.domain.model import Laterality, View, ViewLabel
from tala.shared.config import Settings


class Health(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request: Request) -> Response:
        # The app checks `server` before it connects a computer to a hospital server.
        return Response({"status": "ok", **({"server": "hospital"} if settings.IS_HOSPITAL_SERVER else {})})


class Credentials(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    password = serializers.CharField(max_length=200, trim_whitespace=False)


class Login(APIView):
    authentication_classes = []
    permission_classes = []
    throttle_classes = [LoginThrottle]

    def post(self, request: Request) -> Response:
        credentials = Credentials(data=request.data)
        credentials.is_valid(raise_exception=True)
        name, pin = credentials.validated_data["name"], credentials.validated_data["password"]
        if settings.HOSPITAL_SERVER:
            hospital = hospital_link.sign_in(name, pin)
        else:
            hospital = authenticate(request, username=Hospital.username_for(name), password=pin)
            if hospital is None:
                raise WrongCredentials("Nom de l'hôpital ou code PIN incorrect.")
        return Response(presenters.login(hospital, Session.open(hospital)))


class Setup(APIView):
    """The desktop app's first start: create this computer's account and sign in. Only when the server runs inside the
    app, without a hospital server, and only while there is no account."""

    authentication_classes = []
    permission_classes = []
    throttle_classes = [LoginThrottle]
    parser_classes = [JSONParser]  # a web page open in a browser cannot send JSON here without being allowed to

    def post(self, request: Request) -> Response:
        if not settings.STANDALONE or settings.HOSPITAL_SERVER or Hospital.objects.exists():
            raise NotFound
        credentials = Credentials(data=request.data)
        credentials.is_valid(raise_exception=True)
        name, pin = credentials.validated_data["name"], credentials.validated_data["password"]
        try:
            validate_password(pin)
        except DjangoValidationError as exc:
            raise serializers.ValidationError from exc
        if not Hospital.username_for(name):
            raise serializers.ValidationError
        hospital = Hospital.objects.create_hospital(name, pin)
        return Response(presenters.login(hospital, Session.open(hospital)))


class Logout(APIView):
    def post(self, request: Request) -> Response:
        request.auth.delete()
        return Response(status=204)


class Analyses(APIView):
    def post(self, request: Request) -> Response:
        # Before touching request.FILES: that is what reads the body.
        if int(request.META.get("CONTENT_LENGTH") or 0) > settings.MAX_REQUEST_BYTES:
            raise TooLarge("Envoi trop volumineux.")
        files = request.FILES.getlist("files")
        if not files:
            raise NothingToAnalyse("Ajoutez au moins une image.", [])
        for f in files:
            if f.size > settings.MAX_FILE_BYTES:
                raise TooLarge(f"{f.name} dépasse 150 Mo.")
        uploads, labels = [(f.name, f.read()) for f in files], _labels(request.data.get("labels"))
        if settings.REDIS_URL:
            from tala.api import queue  # only here: importing it needs a Redis address

            status, body = queue.analyse_files(uploads, labels)
            return Response(body, status=status)
        return Response(presenters.analysis(container.use_cases().analyze.execute(uploads, labels)))


def _labels(raw: str | None) -> dict[int, ViewLabel]:
    """`labels` field: {"<position in files>": {"side": "L" or "R", "view": "CC" or "MLO"}}."""
    if not raw:
        return {}
    try:
        return {int(i): ViewLabel(Laterality(v["side"]), View(v["view"])) for i, v in json.loads(raw).items()}
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ParseError from exc


class DemoCases(APIView):
    def get(self, request: Request) -> Response:
        # With a queue, this process does not load the model.
        catalog = container.demo_cases(Settings.from_env()) if settings.REDIS_URL else container.use_cases().demo_cases
        return Response([presenters.demo_case(c) for c in catalog.list()])


class DemoCaseAnalyses(APIView):
    def post(self, request: Request, case_id: str) -> Response:
        if settings.REDIS_URL:
            from tala.api import queue

            status, body = queue.analyse_demo_case(case_id)
            return Response(body, status=status)
        return Response(presenters.analysis(container.use_cases().demo_cases.execute(case_id)))
