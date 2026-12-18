"""Who may use TALA Health, their logins, and the log of what they did. The rules are in service.py."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class Role(models.TextChoices):
    ADMINISTRATOR = "administrator", "Administrateur"  # analyses images, manages the accounts and reads the log
    DOCTOR = "doctor", "Médecin"  # analyses images


class Account(AbstractBaseUser):
    """One person. The password is a 4-digit PIN: service.sign_in limits the attempts."""

    username = models.SlugField("identifiant", max_length=200, unique=True)  # made from the name
    name = models.CharField("nom", max_length=200)
    role = models.CharField("rôle", max_length=20, choices=Role, default=Role.DOCTOR)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    failed_logins = models.PositiveSmallIntegerField(default=0)  # since the last success or lock
    locked_until = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["name"]
    objects = BaseUserManager()

    def __str__(self) -> str:
        return self.name

    @staticmethod
    def username_for(name: str) -> str:
        """"Dr Espérance Mbuyi" -> "dr-esperance-mbuyi": capitals and accents do not matter at login."""
        return slugify(name)

    @property
    def is_administrator(self) -> bool:
        return self.role == Role.ADMINISTRATOR

    def save(self, *args, keep_session: Session | None = None, **kwargs) -> None:
        """A new PIN ends every open session, except `keep_session`: whoever knew the old one is signed out."""
        password_changed = self._password is not None
        super().save(*args, **kwargs)
        if password_changed:
            self.sessions.exclude(pk=keep_session and keep_session.pk).delete()


class Session(models.Model):
    """A signed-in app. Only a hash of its token is stored, so a copy of the database does not let anyone in."""

    LIFETIME = timedelta(hours=12)

    account = models.ForeignKey(Account, on_delete=models.CASCADE, related_name="sessions")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()

    @classmethod
    def open(cls, account: Account) -> str:
        """Returns the token, which cannot be read again afterwards."""
        account.sessions.filter(expires_at__lte=timezone.now()).delete()
        token = secrets.token_urlsafe(32)
        cls.objects.create(account=account, token_hash=cls._hash(token), expires_at=timezone.now() + cls.LIFETIME)
        return token

    @classmethod
    def find(cls, token: str) -> Session | None:
        return cls.objects.select_related("account").filter(
            token_hash=cls._hash(token), expires_at__gt=timezone.now(), account__is_active=True).first()

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()


class Event(models.Model):
    """One line of the access log. Names are copied, so that a line still says who after an account is renamed or
    deleted. Never a file name or anything else about a patient: an exam is named by its reference."""

    class Action(models.TextChoices):
        SIGNED_IN = "signed_in", "Connexion"
        REFUSED = "refused", "Connexion refusée"
        LOCKED = "locked", "Compte bloqué 15 minutes"
        SIGNED_OUT = "signed_out", "Déconnexion"
        ANALYSED = "analysed", "Analyse"
        CREATED = "created", "Compte créé"
        PIN_CHANGED = "pin_changed", "Code PIN changé"
        ROLE_CHANGED = "role_changed", "Rôle changé"
        CLOSED = "closed", "Compte fermé"
        REOPENED = "reopened", "Compte rouvert"
        UPDATE_ALLOWED = "update_allowed", "Mise à jour autorisée"
        EXAM_OPENED = "exam_opened", "Examen ouvert"
        PATIENT_CHANGED = "patient_changed", "Patiente modifiée"
        EXAM_DELETED = "exam_deleted", "Examen supprimé"
        EXAMS_DELETED = "exams_deleted", "Examens supprimés"
        OUTCOME_RECORDED = "outcome_recorded", "Résultat confirmé enregistré"

    at = models.DateTimeField(default=timezone.now, db_index=True)
    action = models.CharField(max_length=20, choices=Action)
    who = models.CharField(max_length=200)  # the account that did it, or the name typed for a refused login
    about = models.CharField(max_length=250, blank=True)  # the account changed, the number of images...
    computer = models.CharField(max_length=45, blank=True)  # address; empty for this computer
