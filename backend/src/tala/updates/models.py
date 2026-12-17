"""The update this hospital knows of: what it is, and whether an administrator allows it. The files are in store.py."""
from __future__ import annotations

from django.db import models


class Update(models.Model):
    """One row at most: see `Update.get`."""

    manifest = models.TextField(blank=True)  # signed: checked each time it is read (manifest.py)
    approved_by = models.CharField(max_length=200, blank=True)  # empty: nobody may install it yet
    systems = models.JSONField(default=list)  # whose installers this hospital needs

    @classmethod
    def get(cls) -> Update:
        return cls.objects.filter(pk=1).first() or cls(pk=1)
