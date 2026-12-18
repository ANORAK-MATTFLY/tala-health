"""The history of exams on this computer (tala.exams). Everyone signed in may read it; administrators delete."""
from __future__ import annotations

from rest_framework import serializers
from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tala.api.authentication import IsAdministrator
from tala.exams import service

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
        found = service.search(request.query_params.get("q", "")[:200], start)
        return Response({"exams": found.exams, "next": found.next})


class Patient(serializers.Serializer):
    name = serializers.CharField(**FIELD)
    number = serializers.CharField(**FIELD)
    birth_date = serializers.RegexField(r"^(\d{4}-\d{2}-\d{2})?$", required=False, allow_blank=True)


class ExamDetail(APIView):
    parser_classes = [JSONParser]

    def get_permissions(self):
        return [IsAdministrator() if self.request.method == "DELETE" else IsAuthenticated()]

    def get(self, request: Request, exam_id: str) -> Response:
        return Response(service.open_exam(exam_id, request.user.name, _computer(request)))

    def patch(self, request: Request, exam_id: str) -> Response:
        patient = Patient(data=request.data.get("patient") or {})
        patient.is_valid(raise_exception=True)
        kept = service.open_exam(exam_id, request.user.name, _computer(request))["patient"]
        changed = service.set_patient(exam_id, {**kept, **patient.validated_data}, request.user.name,
                                      _computer(request))
        return Response({"patient": changed})

    def delete(self, request: Request, exam_id: str) -> Response:
        service.delete(exam_id, request.user.name, _computer(request))
        return Response(status=204)


class Before(serializers.Serializer):
    before = serializers.DateField()


class Deletion(APIView):
    """Every exam analysed before a day."""

    permission_classes = [IsAdministrator]
    parser_classes = [JSONParser]

    def post(self, request: Request) -> Response:
        given = Before(data=request.data)
        given.is_valid(raise_exception=True)
        return Response({"deleted": service.delete_before(given.validated_data["before"], request.user.name,
                                                          _computer(request))})
