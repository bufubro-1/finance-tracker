from django.conf import settings
from django.urls import reverse

from ...services import issue_invitation
from ._member import MemberCommand


class Command(MemberCommand):
    help = "Issue a single-use invitation and print its link once; no mail is sent."

    def run(self, email):
        path = reverse("accept_invitation", args=[issue_invitation(email)])
        # Release settings supply the HTTPS origin; local development prints the path only.
        self.stdout.write((settings.CSRF_TRUSTED_ORIGINS or [""])[0] + path)
