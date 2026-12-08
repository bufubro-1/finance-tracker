"""Shared operator-command guard; interim until the MFA-protected Admin (TASK-026/027)."""

import getpass
from pathlib import Path
import warnings

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.views.decorators.debug import sensitive_variables

from ...services import MembershipError

UNAVAILABLE = "Database unavailable. Run the documented migrations first."


@sensitive_variables("password", "confirmation")
def read_password(label):
    try:
        with warnings.catch_warnings():
            # Never fall back to visible input when a terminal is unavailable.
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass(f"{label}: ")
            confirmation = getpass.getpass("Confirm password: ")
    except (EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        raise CommandError("Password entry canceled or secure terminal unavailable; no user created.") from None
    if not password.strip() or password != confirmation:
        raise CommandError("Passwords must be nonblank and match; no user created.")
    return password


class MemberCommand(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("email")

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        # Connecting would create a missing SQLite file with default permissions.
        if database["ENGINE"] == "django.db.backends.sqlite3" and not Path(database["NAME"]).is_file():
            raise CommandError(UNAVAILABLE)
        try:
            self.run(options["email"])
        except MembershipError as error:
            raise CommandError(str(error)) from None
        except DatabaseError:
            raise CommandError(UNAVAILABLE) from None
