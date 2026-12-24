"""HTTP endpoints. They only translate: the work is done by the use cases."""
from __future__ import annotations

import logging
import time
from collections.abc import Callable

from django.conf import settings
from django.db import transaction
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tala.accounts import service
from tala.accounts.models import Account, Event, Session
from tala.api import container, presenters
from tala.api.authentication import IsAdministrator, LoginThrottle
from tala.api.uploads import read_labels, read_uploads, refuse_too_large
from tala.breast.domain.errors import NothingToAnalyse
from tala.central import service as central
from tala.chest.domain.errors import ModelNotInstalled, UnsuitableScan
from tala.exams import service as exams
from tala.exams.protection import HistoryUnavailable
from tala.hospital_link import exams as shared_history
from tala.hospital_link import service as hospital_link
from tala.shared.config import Settings

log = logging.getLogger("tala")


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
            return Response(presenters.login(*hospital_link.sign_in(name, pin)))
        account = service.sign_in(name, pin, _computer(request))
        return Response(presenters.login(account, Session.open(account)))


class Register(APIView):
    """Anyone creates their own account and signs in (accounts.service.register). Inside the installed app, on the
    hospital server, or passed on to it by a computer connected to one: never on a shared development server."""

    authentication_classes = []
    permission_classes = []
    throttle_classes = [LoginThrottle]
    parser_classes = [JSONParser]  # a web page open in a browser cannot send JSON here without being allowed to

    def post(self, request: Request) -> Response:
        if not (settings.STANDALONE or settings.IS_HOSPITAL_SERVER):
            raise NotFound
        credentials = Credentials(data=request.data)
        credentials.is_valid(raise_exception=True)
        name, pin = credentials.validated_data["name"], credentials.validated_data["password"]
        if settings.HOSPITAL_SERVER:
            return Response(presenters.login(*hospital_link.register(name, pin)))
        account = service.register(name, pin, central.licensed, _computer(request))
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
        refuse_too_large(request)
        uploads = read_uploads(request)
        if not uploads:
            raise NothingToAnalyse("Ajoutez au moins une image.", [])
        labels, started = read_labels(request), time.monotonic()
        if settings.REDIS_URL:
            from tala.api import queue  # only here: importing it needs a Redis address

            status, body = queue.analyse_files(uploads, labels)
        else:
            status, body = 200, presenters.analysis(container.use_cases().analyze.execute(uploads, labels))
        if status == 200:
            exam = central.new_exam()  # the same reference in the history, at TALA Central and in the opinion
            images = "1 image" if len(uploads) == 1 else f"{len(uploads)} images"
            service.record(Event.Action.ANALYSED, request.user.name, f"{images}, examen {exams.reference(exam)}",
                           _computer(request))
            body["saved"] = _keep(exam, body, request)
            if settings.HOSPITAL_SERVER:
                shared_history.sharing.soon()  # the other computers see it at once
            body["exam"] = central.add_exam(body, len(uploads), time.monotonic() - started, exam)
        return Response(body, status=status)


class Views(APIView):
    """What each file shows, before the analysis: the app puts it in the place of its view."""

    def post(self, request: Request) -> Response:
        refuse_too_large(request)
        uploads = read_uploads(request)
        if not uploads:
            raise NothingToAnalyse("Ajoutez au moins une image.", [])
        return Response([presenters.inspection(i) for i in container.inspect_images(uploads)])


def _keep(exam: str, analysis: dict, request: Request) -> bool:
    """In the history. When it cannot be (its key is lost), the result is still given: the doctor needs it."""
    try:
        exams.save(exam, analysis, request.user.name, _computer(request))
    except HistoryUnavailable as exc:
        log.error("Exam not kept: %s", exc)
        return False
    return True


class Chest(APIView):
    """Asked before the app offers it: a scan is hundreds of files to send for nothing."""

    def get(self, request: Request) -> Response:
        return Response({"installed": container.chest_is_installed(Settings.from_env())})


class ChestAnalyses(APIView):
    """The slices of one chest CT scan. Not in the history, which only knows breasts, nor sent to TALA Central."""

    def post(self, request: Request) -> Response:
        refuse_too_large(request)
        uploads = read_uploads(request)
        if not uploads:
            raise UnsuitableScan("Ajoutez les images du scanner.")
        if settings.REDIS_URL:
            if not container.chest_is_installed(Settings.from_env()):
                raise ModelNotInstalled  # no worker would answer
            from tala.api import queue

            status, body = queue.assess_chest_scan(uploads)
        else:
            status, body = 200, presenters.chest_analysis(container.chest().execute(uploads))
        if status == 200:
            service.record(Event.Action.ANALYSED, request.user.name, f"Scanner du thorax, {body['slices']} coupes",
                           _computer(request))
        return Response(body, status=status)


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
