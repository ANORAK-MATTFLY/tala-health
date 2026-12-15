"""Hospital accounts and their logins. One account per hospital, created by an administrator (create_hospital)."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class HospitalManager(BaseUserManager):
    def create_hospital(self, name: str, password: str) -> Hospital:
        hospital = self.model(username=self.model.username_for(name), name=name)
        hospital.set_password(password)
        hospital.save(using=self._db)
        return hospital


class Hospital(AbstractBaseUser):
    username = models.SlugField("identifiant", max_length=200, unique=True)  # made from the name
    name = models.CharField("nom", max_length=200)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["name"]
    objects = HospitalManager()

    def __str__(self) -> str:
        return self.name

    @staticmethod
    def username_for(name: str) -> str:
        """"Hôpital Général de Goma" -> "hopital-general-de-goma": capitals and accents do not matter at login."""
        return slugify(name)

    def save(self, *args, **kwargs) -> None:
        """A new password ends every open session: whoever knew the old one is signed out."""
        password_changed = self._password is not None
        super().save(*args, **kwargs)
        if password_changed:
            self.sessions.all().delete()


class Session(models.Model):
    """A signed-in app. Only a hash of its token is stored, so a copy of the database does not let anyone in."""

    LIFETIME = timedelta(hours=12)

    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name="sessions")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()

    @classmethod
    def open(cls, hospital: Hospital) -> str:
        """Returns the token, which cannot be read again afterwards."""
        hospital.sessions.filter(expires_at__lte=timezone.now()).delete()
        token = secrets.token_urlsafe(32)
        cls.objects.create(hospital=hospital, token_hash=cls._hash(token), expires_at=timezone.now() + cls.LIFETIME)
        return token

    @classmethod
    def find(cls, token: str) -> Session | None:
        return cls.objects.select_related("hospital").filter(
            token_hash=cls._hash(token), expires_at__gt=timezone.now(), hospital__is_active=True).first()

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()
