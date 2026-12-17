"""Updates, for the app and between a computer and its hospital server."""
from __future__ import annotations

import threading

from django.conf import settings
from django.http import HttpResponse
from rest_framework.exceptions import NotFound, ParseError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tala.api.authentication import IsAdministrator
from tala.hospital_link import service as hospital_link
from tala.hospital_link.errors import HospitalServerProblem
from tala.updates import service, store

PIECE = 2 * 1024 * 1024


def _state(request: Request) -> dict:
    """What the app shows. `ready`: the installer can be fetched; `installable`: it is on this computer."""
    if settings.IS_HOSPITAL_SERVER:
        system = request.query_params.get("system", "")
        service.need(system)
        return service.state(system)
    system = service.this_system()
    if not settings.HOSPITAL_SERVER:
        service.need(system)
        state = service.state(system)
        return {**state, "installable": state.get("ready", False)}
    try:
        answer = hospital_link.ask(request.auth, "GET", f"/api/updates?system={system}")
    except HospitalServerProblem:
        return {"version": service.version(), "available": None}
    theirs = answer.data if answer.status_code == 200 else {}  # 404: a server from before updates
    if not theirs.get("available"):
        return {"version": service.version(), "available": None}
    try:
        service.announce(theirs["manifest"])  # checked here too: the server is not trusted
    except service.UpdateProblem:
        return {"version": service.version(), "available": None}
    if theirs["approved"]:
        service.accept_approval()
    mine = service.state(system)
    if mine["available"] is None:
        return mine
    return {**mine, "ready": theirs["ready"], "installable": mine["ready"], "approved": theirs["approved"],
            "progress": mine["progress"] if theirs["ready"] else theirs["progress"],
            "problem": mine["problem"] or theirs["problem"]}


def _for_app(state: dict) -> Response:
    return Response(state if settings.IS_HOSPITAL_SERVER else {k: v for k, v in state.items() if k != "manifest"})


class Updates(APIView):
    def get(self, request: Request) -> Response:
        return _for_app(_state(request))


class Approval(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request: Request) -> Response:
        if settings.HOSPITAL_SERVER:
            answer = hospital_link.ask(request.auth, "POST", "/api/updates/approval", {})
            return _for_app(_state(request)) if answer.status_code == 200 else answer
        service.approve(request.user.name, request.META.get("REMOTE_ADDR") or "")
        return _for_app(_state(request))


class Preparation(APIView):
    """On a computer: get the installer from the hospital server, in the background. The app then follows the state."""

    def post(self, request: Request) -> Response:
        if not settings.HOSPITAL_SERVER:
            return _for_app(_state(request))  # downloaded as soon as it is allowed
        state, system = _state(request), service.this_system()
        if state.get("ready") and not state["installable"]:
            manifest, file = service.file_for(system)
            source = hospital_link.update_source(system, manifest.version, file.size)
            threading.Thread(target=service.receiver.fetch, args=(system, manifest, file, source), daemon=True).start()
        return _for_app(state)


class Installer(APIView):
    """The checked installer, for the app to start once the person agreed."""

    def post(self, request: Request) -> Response:
        return Response({"path": str(service.installer(service.this_system()))})


class UpdatePiece(APIView):
    """On the hospital server: a part of an installer, for a computer."""

    def get(self, request: Request) -> HttpResponse:
        manifest, file = service.file_for(request.query_params.get("system", ""))
        if request.query_params.get("version") != manifest.version or not store.is_complete(manifest, file):
            raise NotFound
        try:
            start = int(request.query_params.get("from", ""))
        except ValueError as exc:
            raise ParseError from exc
        with open(store.path(manifest, file), "rb") as content:
            content.seek(max(start, 0))
            return HttpResponse(content.read(PIECE), content_type="application/octet-stream")
