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
from tala.central import service as central
from tala.hospital_link import service as hospital_link
from tala.hospital_link.errors import HospitalServerProblem
from tala.updates import service, store
from tala.updates.manifest import APP, KINDS, MODEL, kind_of

PIECE = 2 * 1024 * 1024


def _state(request: Request) -> dict:
    """What the app shows, for itself and, under `model`, for the model. `ready`: the file can be fetched;
    `installable`: it is on this computer."""
    if settings.IS_HOSPITAL_SERVER:
        system = request.query_params.get("system", "")
        service.need(system)
        return service.state(system)
    try:
        app = _first(request, service.systems_here())
        model = _one(request, MODEL.systems[0]) if settings.MODEL_VERSION else None
    except HospitalServerProblem:
        app, model = {"version": service.installed(), "available": None}, None
    problem = service.model_problem()
    if problem or (model and model["available"]):
        app["model"] = {**(model or {"version": service.installed(MODEL), "available": None})}
        app["model"]["problem"] = app["model"].get("problem") or problem
    return app


def _first(request: Request, systems: list[str]) -> dict:
    """The first that there is an update for: an older version, or an older hospital server, only knows some of them."""
    state: dict = {}
    for system in systems:
        state = _one(request, system)
        if state["available"]:
            break
    return state


def _one(request: Request, system: str) -> dict:
    if not settings.HOSPITAL_SERVER:
        service.need(system)
        return {**service.state(system), "installable": service.is_here(system)}
    nothing = {"version": service.installed(kind_of(system)), "available": None}
    answer = hospital_link.ask(request.auth, "GET", f"/api/updates?system={system}")
    theirs = answer.data if answer.status_code == 200 else {}  # 404: a server from before updates
    if not theirs.get("available"):
        return nothing
    try:
        announced = service.announce(theirs["manifest"])  # checked here too: the server is not trusted
    except service.UpdateProblem:
        return nothing
    if theirs["approved"]:
        service.accept_approval(announced.kind)
    mine = service.state(system)
    if mine["available"] is None:
        return mine
    here = service.is_here(system)
    return {**mine, "ready": theirs["ready"], "installable": here, "approved": theirs["approved"],
            "progress": mine["progress"] if theirs["ready"] else theirs["progress"],
            "problem": mine["problem"] or theirs["problem"]}


def _for_app(state: dict) -> Response:
    if settings.IS_HOSPITAL_SERVER:
        return Response(state)
    shown = {k: v for k, v in state.items() if k != "manifest"}
    if "model" in shown:
        shown["model"] = {k: v for k, v in shown["model"].items() if k != "manifest"}
    return Response(shown)


class Updates(APIView):
    def get(self, request: Request) -> Response:
        return _for_app(_state(request))


class Approval(APIView):
    """With {"what": "model"}, for the model: allowing one never allows the other."""

    permission_classes = [IsAdministrator]

    def post(self, request: Request) -> Response:
        what = request.data.get("what", APP.name)
        kind = next((k for k in KINDS if k.name == what), None)
        if kind is None:
            raise ParseError
        if settings.HOSPITAL_SERVER:
            answer = hospital_link.ask(request.auth, "POST", "/api/updates/approval", {"what": kind.name})
            return _for_app(_state(request)) if answer.status_code == 200 else answer
        if kind is MODEL:
            refuse_during_a_study()
        service.approve(request.user.name, request.META.get("REMOTE_ADDR") or "", kind)
        return _for_app(_state(request))


def refuse_during_a_study() -> None:
    """Its figures must come from one model and one threshold, from start to end (#36)."""
    study = central.current_study()
    if study:
        raise service.UpdateProblem(
            f"L'étude « {study['name']} » est en cours : le modèle ne peut pas changer avant qu'elle soit close. "
            "L'équipe TALA la clôt quand il le faut.")


class Preparation(APIView):
    """On a computer: get the files from the hospital server, in the background. The app then follows the state."""

    def post(self, request: Request) -> Response:
        state = _state(request)
        if settings.HOSPITAL_SERVER:  # otherwise, downloaded as soon as it is allowed
            wanted = []
            for part, systems in ((state, service.systems_here()), (state.get("model") or {}, list(MODEL.systems))):
                if part.get("available") and part["approved"] and part["ready"] and not part["installable"]:
                    system = next(s for s in systems if service.state(s)["available"])
                    manifest, file = service.file_for(system)
                    source = hospital_link.update_source(system, manifest.version, file.size)
                    wanted.append((system, manifest, file, source))
            threading.Thread(target=lambda: [service.bring(*one) for one in wanted], daemon=True).start()
        return _for_app(state)


class Installer(APIView):
    """The checked installer, for the app to start once the person agreed."""

    def post(self, request: Request) -> Response:
        systems = service.systems_here()
        here = next((s for s in systems if service.state(s)["available"] and service.is_here(s)), systems[0])
        return Response({"path": str(service.installer(here))})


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
