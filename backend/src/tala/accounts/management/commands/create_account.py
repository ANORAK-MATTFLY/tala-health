"""`manage.py create_account`: asks for the person's name, role and 4-digit PIN. Its ID is made from the name."""
from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from tala.accounts import service
from tala.accounts.models import Role


class Command(BaseCommand):
    help = "Create an account. To change its PIN later: manage.py changepassword <ID>"

    def handle(self, *args, **options) -> None:
        name = input("Name: ")
        role = Role.DOCTOR if input("Administrator, who manages the accounts? [Y/n] ").lower() == "n" \
            else Role.ADMINISTRATOR
        pin = getpass("PIN (4 digits): ")
        if pin != getpass("PIN (again): "):
            raise CommandError("The PINs do not match.")
        try:
            account = service.create(name, pin, role, by=service.SERVER)
        except service.Refused as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Account created: {account.name} (ID: {account.username})"))
