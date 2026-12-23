"""The connection to TALA Central (../../../../central), the TALA team's own server, and what waits to be sent there.

Optional: a hospital works the same without it. Nothing here names a patient, except what an administrator might write
in a request for help, though the app asks them not to.
"""
from __future__ import annotations

from django.db import models, transaction


class Link(models.Model):
    """One row at most: see `Link.get`."""

    address = models.CharField(max_length=200, blank=True)  # "https://central.tala.cd"
    key = models.CharField(max_length=200, blank=True)  # empty when only a licence file was loaded
    hospital = models.CharField(max_length=200, blank=True)
    licence = models.TextField(blank=True)
    licence_public_key = models.CharField(max_length=100, blank=True)
    images_allowed = models.BooleanField(default=False)  # by TALA Central, after an agreement with the hospital
    images_accepted = models.BooleanField(default=False)  # by an administrator of the hospital
    release_version = models.CharField(max_length=40, blank=True)
    release_notes = models.TextField(blank=True)
    last_sync = models.DateTimeField(null=True)
    problem = models.CharField(max_length=300, blank=True)
    recent_seconds = models.JSONField(default=list)  # how long the last analyses here took, for TALA Central
    # The study that TALA Central opened for this hospital (#36): id, name, start, end, follow_up_months. {} for none.
    study = models.JSONField(default=dict)

    @classmethod
    def get(cls) -> Link:
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    @property
    def connected(self) -> bool:
        return bool(self.key)


class Outgoing(models.Model):
    """Deleted once received. Sent in this order."""

    class Kind(models.TextChoices):
        EXAM = "exam"
        FEEDBACK = "feedback"
        IMAGE = "image"
        COMPUTER = "computer"  # a computer connected to the hospital server: what TALA Central knows of it
        OUTCOME = "outcome"  # the confirmed outcome of an exam of a study, without the patient
        HELP = "help"  # a request for help to the team (HelpRequest)

    uid = models.CharField(max_length=100, unique=True)  # the same exam or opinion replaces the one that waits
    kind = models.CharField(max_length=10, choices=Kind)
    data = models.JSONField()
    content = models.BinaryField(null=True)  # images: PNG, anonymised

    @classmethod
    def put(cls, uid: str, kind: str, data: dict, content: bytes | None = None) -> None:
        with transaction.atomic():  # a new row, so that the one being sent now can still be deleted without it
            cls.objects.filter(uid=uid).delete()
            cls.objects.create(uid=uid, kind=kind, data=data, content=content)


class HelpRequest(models.Model):
    """A request for help to the TALA team, written by an administrator, and the team's answer. Kept here, where the app
    shows both; on a computer connected to a hospital server, they are kept by that server (#39)."""

    uid = models.CharField(max_length=32, unique=True)  # the same at TALA Central
    at = models.DateTimeField(auto_now_add=True)
    author = models.CharField(max_length=200)
    message = models.TextField()
    logs = models.BooleanField(default=False)  # whether the technical log went with it
    answer = models.TextField(blank=True)
    answered_at = models.DateTimeField(null=True)

