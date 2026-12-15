import re

from django.core.exceptions import ValidationError


class PinValidator:
    """An account's password is a 4-digit PIN. Used by create_hospital and changepassword."""

    def validate(self, password: str, user=None) -> None:
        if not re.fullmatch(r"[0-9]{4}", password):
            raise ValidationError(self.get_help_text())

    def get_help_text(self) -> str:
        return "The PIN must be exactly 4 digits."
