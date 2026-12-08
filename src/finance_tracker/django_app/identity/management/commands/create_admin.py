from django.core.exceptions import ValidationError
from django.core.management.base import CommandError
from django.views.decorators.debug import sensitive_variables

from ...services import create_admin
from ._member import MemberCommand, read_password


class Command(MemberCommand):
    help = "Create the single application Admin identity; the password is prompted, never an argument."

    @sensitive_variables("password")
    def run(self, email):
        password = read_password("Admin password")
        try:
            code = create_admin(email, password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages) + " No user created.") from None
        self.stdout.write(self.style.SUCCESS("Admin created."))
        self.write_code(code)
