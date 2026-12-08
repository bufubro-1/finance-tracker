from django.core.exceptions import ValidationError
from django.core.management.base import CommandError
from django.views.decorators.debug import sensitive_variables

from ...services import create_admin
from ._member import MemberCommand, read_password


class Command(MemberCommand):
    help = "Create a separate application Admin identity; the password is prompted, never an argument."

    @sensitive_variables("password")
    def run(self, email):
        password = read_password("Admin password")
        try:
            create_admin(email, password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages) + " No user created.") from None
        self.stdout.write(self.style.SUCCESS("Admin created."))
