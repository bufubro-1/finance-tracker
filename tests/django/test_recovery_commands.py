"""TASK-007A checks that need neither PostgreSQL nor gpg; the full behavior is in tests/postgres."""

SETUP = r'''
import os
import django
django.setup()
from django.core.management import call_command, CommandError
def fails(text, *args):
    try:
        call_command(*args)
    except CommandError as error:
        assert text in str(error), str(error)
        return str(error)
    raise AssertionError("expected CommandError")
'''


def test_commands_refuse_sqlite_and_incomplete_input(run_django, migrated_prototype):
    run_django(SETUP + r'''
os.mkdir("out", 0o700)
name = "FINANCE_TRACKER_BACKUP_PASSPHRASE"
fails(name, "backup_database", "out")
os.environ[name] = "short-synthetic"
assert "short-synthetic" not in fails(name, "backup_database", "out")
fails(name, "restore_database", "file")
os.environ[name] = "synthetic-passphrase-long-enough"
fails("requires PostgreSQL", "backup_database", "out")
fails("requires PostgreSQL", "restore_database", "file")
fails("requires PostgreSQL", "restore_database", "--undo", "x", "--confirm", "x")
fails("Give a backup FILE or --undo", "restore_database")
fails("Give a backup FILE or --undo", "restore_database", "file", "--undo", "x")
fails("--confirm", "restore_database", "--undo", "x")
fails("--confirm", "restore_database", "file", "--safety-directory", "out")
fails("--safety-directory", "restore_database", "file", "--confirm", "x")
assert os.listdir("out") == []
''')


def test_passphrase_file_form_is_accepted(run_django, migrated_prototype, prototype_env, tmp_path):
    secret = tmp_path / "passphrase"
    secret.write_text("synthetic-passphrase-from-file\n")
    secret.chmod(0o600)
    prototype_env["FINANCE_TRACKER_BACKUP_PASSPHRASE_FILE"] = str(secret)
    run_django(SETUP + r'''
fails("requires PostgreSQL", "backup_database", ".")  # past the passphrase check
''')


def test_no_web_route_reaches_recovery(run_django, migrated_prototype):
    run_django(SETUP + r'''
import sys
from django.urls import get_resolver
from django.test import Client
routes = [str(p.pattern) + " " + str(p.callback.__module__) for p in get_resolver().url_patterns]
assert len(routes) > 30
assert not [r for r in routes if any(w in r.lower() for w in ("backup", "restore", "recovery", "yedek"))]
Client().get("/login/", HTTP_HOST="127.0.0.1")
assert "finance_tracker.django_app.recovery" not in sys.modules
''')


def test_undo_help_names_what_is_lost(run_django):
    result = run_django("from django.core.management import execute_from_command_line\n"
                        "execute_from_command_line(['django', 'restore_database', '--help'])")
    text = " ".join(result.stdout.split())
    assert "made since the restore are not carried over" in text and "sessions and open invitations end" in text
