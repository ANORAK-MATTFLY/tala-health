"""The images of a request."""
from __future__ import annotations

import json

from django.conf import settings
from rest_framework.exceptions import ParseError
from rest_framework.request import Request

from tala.api.errors import TooLarge
from tala.breast.domain.model import Laterality, View, ViewLabel


def read_uploads(request: Request) -> list[tuple[str, bytes]]:
    for f in request.FILES.getlist("files"):
        if f.size > settings.MAX_FILE_BYTES:
            raise TooLarge(f"{f.name} dépasse 150 Mo.")
    return [(f.name, f.read()) for f in request.FILES.getlist("files")]


def refuse_too_large(request: Request) -> None:
    """Before touching request.FILES or request.data: that is what reads the body."""
    if int(request.META.get("CONTENT_LENGTH") or 0) > settings.MAX_REQUEST_BYTES:
        raise TooLarge("Envoi trop volumineux.")


def read_labels(request: Request) -> dict[int, ViewLabel]:
    """`labels` field: {"<position in files>": {"side": "L" or "R", "view": "CC" or "MLO"}}."""
    raw = request.data.get("labels")
    if not raw:
        return {}
    try:
        return {int(i): ViewLabel(Laterality(v["side"]), View(v["view"])) for i, v in json.loads(raw).items()}
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ParseError from exc
