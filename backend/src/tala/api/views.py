"""HTTP endpoints. They only translate: the work is done by the use cases."""
from __future__ import annotations

import json

from django.conf import settings
from rest_framework.exceptions import ParseError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tala.api import container, presenters
from tala.api.errors import TooLarge
from tala.breast.domain.errors import NothingToAnalyse
from tala.breast.domain.model import Laterality, View, ViewLabel


class Health(APIView):
    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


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
        report = container.use_cases().analyze.execute(
            [(f.name, f.read()) for f in files], _labels(request.data.get("labels")))
        return Response(presenters.analysis(report))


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
        return Response([presenters.demo_case(c) for c in container.use_cases().demo_cases.list()])


class DemoCaseAnalyses(APIView):
    def post(self, request: Request, case_id: str) -> Response:
        return Response(presenters.analysis(container.use_cases().demo_cases.execute(case_id)))
