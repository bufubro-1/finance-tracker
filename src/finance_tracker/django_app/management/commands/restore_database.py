import os

from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError

from ...configuration import read_secret
from ...recovery import RecoveryError, restore_backup, undo_restore
from .backup_database import PASSPHRASE

ACCESS_REVIEW = (
    "Passwords, suspensions and Admin keys are those of the database now live: "
    "review them as described in docs/SETUP.md before members return."
)
SCHEDULES_PAUSED = (
    "Automatic reports are paused for every User. When the database is checked, resume them with "
    "run_scheduled_jobs --resume; reports that fell due before that are not made."
)


class Command(BaseCommand):
    help = (
        "Validate an encrypted backup; with --safety-directory and --confirm, also put it in place of the live "
        "database. --undo puts the kept previous database back: changes made since the restore are not carried over, "
        "and its old sessions and open invitations end."
    )

    def add_arguments(self, parser):
        parser.add_argument("file", nargs="?", help="The .dump.gpg file; its .json manifest must be beside it.")
        parser.add_argument("--safety-directory", help="Private directory for a backup of live, made before the swap.")
        parser.add_argument("--undo", metavar="PREVIOUS_DB", help="Name reported by the restore.")
        parser.add_argument("--confirm", metavar="LIVE_DB_NAME", help="Exact name of the live database to replace.")

    def handle(self, *args, **options):
        file, undo, confirm = options["file"], options["undo"], options["confirm"]
        safety = options["safety_directory"]
        if (file is None) == (undo is None):
            raise CommandError("Give a backup FILE or --undo, not both.")
        if confirm is None and (undo is not None or safety is not None):
            raise CommandError("--undo and --safety-directory need --confirm with the live database name.")
        if file is not None and confirm is not None and safety is None:
            raise CommandError("--confirm needs --safety-directory.")
        try:
            if undo is not None:
                undone = undo_restore(undo, confirm=confirm)
                self.stdout.write(self.style.SUCCESS(f"Previous database is live again. The undone one is kept: {undone}"))
                self.stdout.write("Its old sessions, enrollment codes and open invitations have ended.")
                self.stdout.write(ACCESS_REVIEW)
                self.stdout.write(SCHEDULES_PAUSED)
                return
            result = restore_backup(file, passphrase=read_secret(os.environ, PASSPHRASE, minimum=20),
                                    safety_directory=safety, confirm=confirm)
        except (ImproperlyConfigured, RecoveryError) as error:
            raise CommandError(str(error)) from None
        self.stdout.write(self.style.SUCCESS(f"Backup of {result.created_at.isoformat()} is valid."))
        if result.previous_database is None:
            self.stdout.write("Nothing was changed.")
            return
        self.stdout.write(self.style.SUCCESS("The backup is live. All sessions and open invitations have ended."))
        self.stdout.write(ACCESS_REVIEW)
        self.stdout.write(SCHEDULES_PAUSED)
        self.stdout.write(f"Previous database, for --undo: {result.previous_database}")
        self.stdout.write(f"Safety backup: {result.safety_backup}")
