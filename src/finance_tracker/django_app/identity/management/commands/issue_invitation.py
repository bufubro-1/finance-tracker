from django.conf import settings
from django.core.management.base import CommandError
from django.urls import reverse

from ...services import issue_invitation
from ._member import MemberCommand


class Command(MemberCommand):
    help = "Issue a single-use invitation and print its path once; development only, no mail."

    def handle(self, *args, **options):
        # DEC-031: release invitations stay closed until Admin and MFA exist (TASK-026/027).
        if settings.SETTINGS_MODULE != "finance_tracker.django_app.settings":
            raise CommandError("Invitations can be issued only with the development settings.")
        super().handle(*args, **options)

    def run(self, email):
        self.stdout.write(reverse("accept_invitation", args=[issue_invitation(email)]))
