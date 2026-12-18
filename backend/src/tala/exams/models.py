"""The exams analysed here. What could name a patient is encrypted (protection.py); the result never changes."""
from __future__ import annotations

from django.db import models
from django.utils import timezone


class ResultsNeverChange(Exception):
    pass


class Exam(models.Model):
    id = models.CharField(primary_key=True, max_length=32)  # also its reference at TALA Central
    at = models.DateTimeField(default=timezone.now, db_index=True)
    analysed_by = models.CharField(max_length=200)  # an account's name, copied
    computer = models.CharField(max_length=45, blank=True)  # its address; empty for this computer
    model = models.CharField(max_length=200)
    model_version = models.CharField(max_length=20, blank=True)
    threshold = models.FloatField()
    app_version = models.CharField(max_length=20)
    # Per breast, its side and outcome ("R", "suspicious"): for the list, without opening every exam. Names nobody.
    summary = models.JSONField(default=list)
    # Encrypted: the result of each breast and view, with file names, and the model's evaluation. Never changed.
    sealed_result = models.BinaryField()
    # Encrypted: the patient's details, which a doctor may complete or correct.
    sealed_patient = models.BinaryField()
    # On a computer connected to a hospital server: the server has it as it is here.
    on_server = models.BooleanField(default=False)
    # The study of TALA Central it is part of (#36), from its date; "" for none. Its confirmed outcome, which names
    # nobody: {"breasts": {"L": "cancer"}} or {"excluded": "why"}; {} while it is missing.
    study = models.CharField(max_length=40, blank=True, db_index=True)
    outcome = models.JSONField(default=dict)
    outcome_by = models.CharField(max_length=200, blank=True)
    outcome_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-at", "-id"]

    def save(self, *args, **kwargs) -> None:
        if not self._state.adding:
            raise ResultsNeverChange("A result is never changed: analyse again to make another exam.")
        super().save(*args, **kwargs)


class Forgotten(models.Model):
    """An exam deleted for good. On the hospital server, the computers follow this list, by `id`, to delete their copy.
    Only its reference: nothing about it."""

    exam = models.CharField(max_length=32, unique=True)
    at = models.DateTimeField(default=timezone.now)
    server_id = models.BigIntegerField(null=True)  # on a computer: its `id` on the hospital server, which it follows
