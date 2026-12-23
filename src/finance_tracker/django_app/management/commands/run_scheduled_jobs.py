from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection

from ...identity.management.commands._member import UNAVAILABLE
from ...schedule import resume_schedules, run_due_reminders, run_due_reports
from ...services import utc_now


class Command(BaseCommand):
    help = "Make the monthly reports that are due, once each, and send the due reminder emails; start it every few minutes. Prints counts only."

    def add_arguments(self, parser):
        parser.add_argument("--resume", action="store_true", help=(
            "Only end the pause that a restore or its undo set. Reports that fell due before now are not made."))

    def handle(self, *args, **options):
        # Connecting would create a missing SQLite file with default permissions.
        if connection.vendor == "sqlite" and not Path(connection.settings_dict["NAME"]).is_file():
            raise CommandError(UNAVAILABLE)
        try:
            if options["resume"]:
                self.stdout.write(f"Schedules resumed: {resume_schedules(clock=utc_now)}")
                return
        except DatabaseError:
            raise CommandError(UNAVAILABLE) from None
        problems = []
        # Reports first, so that a slow mail server never delays them; a fault in one part does not stop the other.
        for name, run, problem in (
            ("Reports", run_due_reports, "Some reports could not be made because of an unexpected error; the next run retries them."),
            ("Reminders", run_due_reminders, "Some reminders could not be processed because of an unexpected error."),
        ):
            try:
                counts = run(clock=utc_now)
            except DatabaseError:
                problems.append(UNAVAILABLE)
                continue
            self.stdout.write(f"{name}: " + ", ".join(f"{number} {outcome}" for outcome, number in counts.items()))
            if counts["errors"]:
                problems.append(problem)
        if problems:
            raise CommandError(" ".join(dict.fromkeys(problems)))
