"""The updates this hospital knows of: what they are, and whether an administrator allows them. Files: store.py."""
from __future__ import annotations

from django.db import models

from tala.updates.manifest import APP, Kind


class Update(models.Model):
    """One row at most for the app, and one for the model: see `Update.get`."""

    manifest = models.TextField(blank=True)  # signed: checked each time it is read (manifest.py)
    approved_by = models.CharField(max_length=200, blank=True)  # empty: nobody may install it yet
    systems = models.JSONField(default=list)  # whose installers this hospital needs

    @classmethod
    def get(cls, kind: Kind = APP) -> Update:
        pk = 1 if kind is APP else 2
        return cls.objects.filter(pk=pk).first() or cls(pk=pk)
