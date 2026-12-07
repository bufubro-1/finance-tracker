from ...services import MembershipError, revoke_invitation
from ._member import MemberCommand


class Command(MemberCommand):
    help = "Revoke every unused invitation for an address."

    def run(self, email):
        if not revoke_invitation(email):
            raise MembershipError("No unused invitation for that address; nothing changed.")
        self.stdout.write(self.style.SUCCESS("Invitation revoked."))
