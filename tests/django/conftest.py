"""Django scenarios run in child interpreters, isolated from TASK-001 fixtures."""

import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


def _prototype_env(directory):
    directory.chmod(0o700)
    env = {k: v for k, v in os.environ.items() if not k.startswith((
        "FINANCE_TRACKER_", "DJANGO_", "GEMINI_", "TELEGRAM_", "STREAMLIT_",
    ))}
    env.update(
        # This checkout is authoritative even when reusing another venv's dependencies.
        PYTHONPATH=str(Path(__file__).resolve().parents[2] / "src"),
        DJANGO_SETTINGS_MODULE="finance_tracker.django_app.settings",
        FINANCE_TRACKER_DJANGO_SECRET_KEY="synthetic-test-key-no-live-credentials-" * 2,
        FINANCE_TRACKER_PROTOTYPE_DATABASE_PATH=str(directory / "prototype.sqlite3"),
        FINANCE_TRACKER_DATABASE_PATH=str(directory / "legacy.sqlite3"),
    )
    return env


def _run_django(script, env, cwd, success=True):
    result = subprocess.run(
        [sys.executable, "-c", "from pathlib import Path; import finance_tracker; "
         "assert Path(finance_tracker.__file__).resolve().is_relative_to("
         + repr(str(Path(__file__).resolve().parents[2])) + ");\n" + script],
        env=env, cwd=cwd, capture_output=True, text=True, timeout=30,
    )
    if success:
        assert result.returncode == 0, result.stdout + result.stderr
    return result


@pytest.fixture
def prototype_env(tmp_path):
    return _prototype_env(tmp_path)


@pytest.fixture
def run_django(prototype_env, tmp_path):
    def run(script, *, env=None, success=True):
        return _run_django(script, prototype_env if env is None else env, tmp_path, success)
    return run


@pytest.fixture(scope="session")
def migrated_template(tmp_path_factory):
    """Run the real migrations once per test run; tests only ever get a copy."""
    directory = tmp_path_factory.mktemp("migrated-template")
    env = _prototype_env(directory)
    _run_django('''
import os
os.umask(0o077)
import django
django.setup()
from django.core.management import call_command
call_command("migrate", interactive=False, verbosity=0)
''', env, directory)
    return Path(env["FINANCE_TRACKER_PROTOTYPE_DATABASE_PATH"])


@pytest.fixture
def migrated_prototype(migrated_template, prototype_env):
    # shutil.copy keeps the 0600 mode that the application requires.
    shutil.copy(migrated_template, prototype_env["FINANCE_TRACKER_PROTOTYPE_DATABASE_PATH"])
