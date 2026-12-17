"""A computer and its hospital server share the history of exams (tala.exams), in the background.

The computer gives the server the exams it does not have yet, and deletes its copy of those the server deleted. It does
so with the login of anyone signed in here, as for what goes to TALA Central: without one, it waits.
"""
from __future__ import annotations

import logging

from tala.exams import service as exams
from tala.hospital_link import connection
from tala.hospital_link import service as hospital_link
from tala.hospital_link.connection import UNREACHABLE
from tala.hospital_link.errors import HospitalServerProblem
from tala.shared.background import Background

EVERY_SECONDS = 60
log = logging.getLogger("tala")
sharing = Background(EVERY_SECONDS, "The history was not shared with the hospital server")


def start() -> None:
    sharing.start(share)


def share() -> None:
    signed_in = hospital_link.logins.all()
    if not signed_in:
        return
    token = signed_in[-1][1]
    try:
        _send(token)
        _follow(token)
    except (*UNREACHABLE, HospitalServerProblem) as exc:
        log.warning("History not shared with the hospital server: %r", exc)


def _send(token: str) -> None:
    while batch := exams.waiting():
        status, _ = connection.ask("POST", "/api/breast/exams/incoming", batch, token)
        if status != 204:
            log.error("The hospital server refused exams: %s", status)
            return  # tried again later; an older server does not know them yet
        exams.mark_sent(batch)


def _follow(token: str) -> None:
    while True:
        status, deleted = connection.ask("GET", f"/api/breast/exams/deleted?after={exams.last_followed()}",
                                         token=token)
        if status != 200 or not deleted:
            return
        exams.follow(deleted)
