from ...services import reset_admin_mfa
from ._member import MemberCommand


class Command(MemberCommand):
    help = "Lost-factor recovery: remove the Admin's keys, end Admin sessions and print a new enrollment code."

    def run(self, email):
        code = reset_admin_mfa(email)
        self.stdout.write(self.style.SUCCESS("Admin keys removed and Admin sessions ended."))
        self.write_code(code)
