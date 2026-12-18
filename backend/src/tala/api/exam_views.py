"""The history of exams (tala.exams). Everyone signed in may read it; administrators delete.

On a computer connected to a hospital server, the history is the server's, with this computer's exams that it does not
have yet. When the server does not answer, it is this computer's own exams, and it says so. Deleting needs the server: a
deletion must reach every computer.
"""
from __future__ import annotations

from django.conf import settings
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ParseError
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tala.api.authentication import IsAdministrator
from tala.exams import service
from tala.hospital_link import service as hospital_link
from tala.hospital_link.errors import HospitalServerProblem

ONLY_HERE = ("Le serveur de l'hôpital ne répond pas : seuls les examens faits sur cet ordinateur sont affichés.")

FIELD = {"max_length": 200, "required": False, "allow_blank": True}


def _computer(request: Request) -> str:
    return request.META.get("REMOTE_ADDR") or ""


class Exams(APIView):
    """`q`: words of the name or number; `from`: the `next` of the page before."""

    def get(self, request: Request) -> Response:
        try:
            start = max(int(request.query_params.get("from") or 0), 0)
        except ValueError as exc:
            raise ParseError from exc
        words = request.query_params.get("q", "")[:200]
        missing = request.query_params.get("missing") == "1"  # the exams of the study whose outcome is missing
        if settings.HOSPITAL_SERVER:
            try:
                query = request.META.get("QUERY_STRING", "")
                answer = hospital_link.ask(request.auth, "GET", f"{request.path}?{query}")
            except HospitalServerProblem:
                found = service.search(words, start)  # the study is the server's: not here
                return Response({"exams": found.exams, "next": found.next, "only_here": ONLY_HERE, "study": None})
            if answer.status_code != 200 or start:
                return answer
            theirs = answer.data["exams"]
            known = {e["id"] for e in theirs}
            mine = [e for e in service.search(words, 0, waiting_only=True).exams if e["id"] not in known]
            return Response({**answer.data, "exams": [*mine, *theirs]})
        found = service.search(words, start, outcome_missing=missing)
        return Response({"exams": found.exams, "next": found.next, "study": service.study_summary()})


class Patient(serializers.Serializer):
    name = serializers.CharField(**FIELD)
    number = serializers.CharField(**FIELD)
    birth_date = serializers.RegexField(r"^(\d{4}-\d{2}-\d{2})?$", required=False, allow_blank=True)


class ExamDetail(APIView):
    parser_classes = [JSONParser]

    def get_permissions(self):
        return [IsAdministrator() if self.request.method == "DELETE" else IsAuthenticated()]

    def get(self, request: Request, exam_id: str) -> Response:
        if settings.HOSPITAL_SERVER:
            try:
                answer = hospital_link.forward(request.auth, request)
                if answer.status_code != 404:
                    return answer
            except HospitalServerProblem:
                pass  # its own copy, when it has one
        return Response(service.open_exam(exam_id, request.user.name, _computer(request)))

    def patch(self, request: Request, exam_id: str) -> Response:
        patient = Patient(data=request.data.get("patient") or {})
        patient.is_valid(raise_exception=True)
        if settings.HOSPITAL_SERVER:
            return self._patch_there(request, exam_id, patient.validated_data)
        kept = service.open_exam(exam_id, request.user.name, _computer(request))["patient"]
        changed = service.set_patient(exam_id, {**kept, **patient.validated_data}, request.user.name,
                                      _computer(request))
        return Response({"patient": changed})

    def _patch_there(self, request: Request, exam_id: str, given: dict) -> Response:
        mine = service.has(exam_id)
        try:
            answer = hospital_link.ask(request.auth, "PATCH", request.path, {"patient": given})
        except HospitalServerProblem:
            if not mine:
                raise
            kept = service.open_exam(exam_id, request.user.name)["patient"]
            service.set_patient_here(exam_id, {**kept, **given}, request.user.name)  # sent when it answers
            return Response({"patient": {**kept, **given}})
        if answer.status_code == 404 and mine:  # it has not received it yet
            kept = service.open_exam(exam_id, request.user.name)["patient"]
            service.set_patient_here(exam_id, {**kept, **given}, request.user.name)
            return Response({"patient": {**kept, **given}})
        if answer.status_code == 200 and mine:
            service.set_patient(exam_id, answer.data["patient"], request.user.name)  # the same here
        return answer

    def delete(self, request: Request, exam_id: str) -> Response:
        if settings.HOSPITAL_SERVER:
            answer = hospital_link.forward(request.auth, request)
            if answer.status_code == 204 or (answer.status_code == 404 and not service.has_waiting(exam_id)):
                service.delete_here([exam_id])
            return answer
        service.delete(exam_id, request.user.name, _computer(request))
        return Response(status=204)


class Outcome(APIView):
    """The confirmed outcome of an exam of a study: {"breasts": {"L": "cancer", ...}}, or {"excluded": "why"}."""

    parser_classes = [JSONParser]

    def put(self, request: Request, exam_id: str) -> Response:
        if settings.HOSPITAL_SERVER:
            return hospital_link.forward(request.auth, request)  # the study is the server's
        given = request.data if isinstance(request.data, dict) else {}
        return Response({"outcome": service.set_outcome(exam_id, given, request.user.name, _computer(request))})


class Before(serializers.Serializer):
    before = serializers.DateField()


class Deletion(APIView):
    """Every exam analysed before a day."""

    permission_classes = [IsAdministrator]
    parser_classes = [JSONParser]

    def post(self, request: Request) -> Response:
        given = Before(data=request.data)
        given.is_valid(raise_exception=True)
        if settings.HOSPITAL_SERVER:
            day = given.validated_data["before"]
            answer = hospital_link.ask(request.auth, "POST", request.path, {"before": str(day)})
            if answer.status_code == 200:
                service.delete_here(service.before(given.validated_data["before"]))
            return answer
        return Response({"deleted": service.delete_before(given.validated_data["before"], request.user.name,
                                                          _computer(request))})


class Sent(serializers.Serializer):
    id = serializers.RegexField(r"^[0-9a-f]{32}$")
    at = serializers.DateTimeField()
    analysed_by = serializers.CharField(max_length=200)
    model = serializers.CharField(max_length=200)
    model_version = serializers.CharField(max_length=20, allow_blank=True)
    threshold = serializers.FloatField(min_value=0, max_value=1)
    app_version = serializers.CharField(max_length=20)
    summary = serializers.JSONField()
    result = serializers.JSONField()
    patient = serializers.JSONField()


class Incoming(APIView):
    """On the hospital server: the exams of a computer."""

    parser_classes = [JSONParser]

    def post(self, request: Request) -> Response:
        if not settings.IS_HOSPITAL_SERVER:
            raise NotFound
        items = Sent(data=request.data, many=True)
        items.is_valid(raise_exception=True)
        service.received([{**i, "at": i["at"].isoformat()} for i in items.validated_data], _computer(request))
        return Response(status=204)


class Deleted(APIView):
    """On the hospital server: the exams deleted after `after`, for the computers to delete their copy."""

    def get(self, request: Request) -> Response:
        if not settings.IS_HOSPITAL_SERVER:
            raise NotFound
        try:
            after = int(request.query_params.get("after") or 0)
        except ValueError as exc:
            raise ParseError from exc
        return Response(service.forgotten_after(after))
