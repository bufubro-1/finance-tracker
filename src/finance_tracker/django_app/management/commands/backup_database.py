import os

from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError

from ...configuration import read_secret
from ...recovery import RecoveryError, create_backup

PASSPHRASE = "FINANCE_TRACKER_BACKUP_PASSPHRASE"


class Command(BaseCommand):
    help = f"Write a verified, encrypted PostgreSQL backup. The passphrase comes from {PASSPHRASE} or its _FILE form."

    def add_arguments(self, parser):
        parser.add_argument("directory", help="Existing directory that only you can access (mode 0700).")

    def handle(self, *args, **options):
        try:
            path = create_backup(options["directory"], passphrase=read_secret(os.environ, PASSPHRASE, minimum=20))
        except (ImproperlyConfigured, RecoveryError) as error:
            raise CommandError(str(error)) from None
        self.stdout.write(self.style.SUCCESS(f"Verified backup: {path}"))
        self.stdout.write("Keep it together with its .json manifest, and copy both off this device.")
