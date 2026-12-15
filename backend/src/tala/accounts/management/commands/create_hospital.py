"""`manage.py create_hospital`: asks for the hospital's name and 4-digit PIN. Its ID is made from the name."""
from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from tala.accounts.models import Hospital


class Command(BaseCommand):
    help = "Create a hospital account. To change its PIN later: manage.py changepassword <ID>"

    def handle(self, *args, **options) -> None:
        hospital = Hospital(name=input("Hospital name: ").strip())
        hospital.username = Hospital.username_for(hospital.name)
        if not hospital.username:
            raise CommandError("The name needs at least one letter or digit.")
        if Hospital.objects.filter(username=hospital.username).exists():
            raise CommandError("A hospital with this name already has an account. Add its town, for example.")
        try:
            hospital.full_clean(exclude=["password"])
            password = getpass("PIN (4 digits): ")
            if password != getpass("PIN (again): "):
                raise CommandError("The PINs do not match.")
            validate_password(password, hospital)
        except ValidationError as exc:
            raise CommandError("\n".join(exc.messages)) from exc
        Hospital.objects.create_hospital(hospital.name, password)
        self.stdout.write(self.style.SUCCESS(f"Account created: {hospital.name} (ID: {hospital.username})"))
