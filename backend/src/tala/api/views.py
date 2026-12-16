"""HTTP endpoints. They only translate: the work is done by the use cases."""
from __future__ import annotations

import json
from collections.abc import Callable

from django.conf import settings
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ParseError
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tala.accounts import service
from tala.accounts.models import Account, Event, Role, Session
from tala.api import container, hospital_link, presenters
from tala.api.authentication import IsAdministrator, LoginThrottle
from tala.api.errors import TooLarge
from tala.breast.domain.errors import NothingToAnalyse
from tala.breast.domain.model import Laterality, View, ViewLabel
from tala.shared.config import Settings


class Health(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request: Request) -> Response:
        # The app checks `server` before it connects a computer to a hospital server.
        return Response({"status": "ok", **({"server": "hospital"} if settings.IS_HOSPITAL_SERVER else {})})


def _computer(request: Request) -> str:
    return request.META.get("REMOTE_ADDR") or ""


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
            account, token = hospital_link.sign_in(name, pin)
        else:
            account = service.sign_in(name, pin, _computer(request))
            token = Session.open(account)
        return Response(presenters.login(account, token))


class Setup(APIView):
    """The desktop app's first start: create this computer's first account, an administrator, and sign in. Only when the
    server runs inside the app, without a hospital server, and only while there is no account."""

    authentication_classes = []
    permission_classes = []
    throttle_classes = [LoginThrottle]
    parser_classes = [JSONParser]  # a web page open in a browser cannot send JSON here without being allowed to

    def post(self, request: Request) -> Response:
        if not settings.STANDALONE or settings.HOSPITAL_SERVER or Account.objects.exists():
            raise NotFound
        credentials = Credentials(data=request.data)
        credentials.is_valid(raise_exception=True)
        name = credentials.validated_data["name"]
        account = service.create(name, credentials.validated_data["password"], Role.ADMINISTRATOR, by=name)
        return Response(presenters.login(account, Session.open(account)))


class Logout(APIView):
    def post(self, request: Request) -> Response:
        if settings.HOSPITAL_SERVER:
            hospital_link.sign_out(request.auth)
        else:
            service.sign_out(request.auth, _computer(request))
        return Response(status=204)


class PinChange(serializers.Serializer):
    current = serializers.CharField(max_length=200)
    new = serializers.CharField(max_length=200)


class OwnPin(APIView):
    """Change one's own PIN. The other computers where it is signed in are signed out."""

    def post(self, request: Request) -> Response:
        pins = PinChange(data=request.data)
        pins.is_valid(raise_exception=True)
        current, new = pins.validated_data["current"], pins.validated_data["new"]
        if settings.HOSPITAL_SERVER:
            return hospital_link.change_own_pin(request.auth, current, new)
        try:
            service.check_pin(request.user, current, _computer(request))
        except service.WrongPin as exc:  # not a 401, which would sign the app out
            raise service.Refused("Le code PIN actuel est incorrect.") from exc
        service.change_pin(request.user, new, request.user.name, _computer(request), keep_session=request.auth)
        return Response(status=204)


class AdministratorView(APIView):
    """On a computer connected to a hospital server, the accounts are there: the request is passed on."""

    permission_classes = [IsAdministrator]

    def answer(self, request: Request, here: Callable[[], Response]) -> Response:
        return hospital_link.forward(request.auth, request) if settings.HOSPITAL_SERVER else here()


class NewAccount(Credentials):
    role = serializers.CharField(max_length=20)


class Accounts(AdministratorView):
    def get(self, request: Request) -> Response:
        return self.answer(request, lambda: Response(
            [presenters.account(a) for a in Account.objects.order_by("username")]))

    def post(self, request: Request) -> Response:
        def create() -> Response:
            new = NewAccount(data=request.data)
            new.is_valid(raise_exception=True)
            created = service.create(new.validated_data["name"], new.validated_data["password"],
                                     new.validated_data["role"], request.user.name, _computer(request))
            return Response(presenters.account(created), status=201)

        return self.answer(request, create)


class AccountChange(serializers.Serializer):
    password = serializers.CharField(max_length=200, required=False)
    role = serializers.CharField(max_length=20, required=False)
    active = serializers.BooleanField(required=False)


class AccountDetail(AdministratorView):
    def patch(self, request: Request, account_id: int) -> Response:
        def change() -> Response:
            account = Account.objects.filter(pk=account_id).first()
            if account is None:
                raise NotFound
            changes = AccountChange(data=request.data)
            changes.is_valid(raise_exception=True)
            by, computer = request.user.name, _computer(request)
            with transaction.atomic():  # all of them, or none
                if "role" in changes.validated_data:
                    service.change_role(account, changes.validated_data["role"], by, computer)
                if "active" in changes.validated_data:
                    service.set_active(account, changes.validated_data["active"], by, computer)
                if "password" in changes.validated_data:
                    keep = request.auth if account == request.user else None
                    service.change_pin(account, changes.validated_data["password"], by, computer, keep_session=keep)
            return Response(presenters.account(account))

        return self.answer(request, change)


class Events(AdministratorView):
    """The access log, newest first."""

    LIMIT = 500

    def get(self, request: Request) -> Response:
        return self.answer(request, lambda: Response(
            [presenters.event(e) for e in Event.objects.order_by("-at", "-pk")[:self.LIMIT]]))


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
        else:
            status, body = 200, presenters.analysis(container.use_cases().analyze.execute(uploads, labels))
        if status == 200:
            images = "1 image" if len(files) == 1 else f"{len(files)} images"
            service.record(Event.Action.ANALYSED, request.user.name, images, _computer(request))
        return Response(body, status=status)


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
