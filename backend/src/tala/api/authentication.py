"""Who is calling: the app sends the token it got at login as `Authorization: Bearer <token>`."""
from __future__ import annotations

from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.throttling import AnonRateThrottle

from tala.accounts.models import Hospital, Session


class BearerAuthentication(BaseAuthentication):
    def authenticate(self, request: Request) -> tuple[Hospital, Session] | None:
        scheme, _, token = get_authorization_header(request).decode("latin-1").partition(" ")
        if scheme.lower() != "bearer":
            return None
        session = Session.find(token.strip())
        if session is None:
            raise AuthenticationFailed
        return session.hospital, session

    def authenticate_header(self, request: Request) -> str:
        return "Bearer"  # makes refused requests a 401 rather than a 403


class LoginThrottle(AnonRateThrottle):
    """Slows down password guessing, per client address."""

    rate = "10/min"
