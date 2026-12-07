from ...services import suspend_user
from ._member import MemberCommand


class Command(MemberCommand):
    help = "Deactivate a member and delete their sessions."

    def run(self, email):
        suspend_user(email)
        self.stdout.write(self.style.SUCCESS("Member suspended."))
