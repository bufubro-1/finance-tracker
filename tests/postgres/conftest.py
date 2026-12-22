"""Real PostgreSQL 17 tests (TASK-003). Disposable databases only; never the development database.

FINANCE_TRACKER_TEST_POSTGRES_{HOST,PORT,USER,PASSWORD}[,_DATABASE maintenance db, default postgres].
Missing or unreachable: skip, unless FINANCE_TRACKER_REQUIRE_POSTGRES=1, which fails instead (CI).
"""

from functools import partial
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

import pytest

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("HOST", "PORT", "USER", "PASSWORD")


def _unavailable(reason):
    if os.environ.get("FINANCE_TRACKER_REQUIRE_POSTGRES") == "1":
        pytest.fail("PostgreSQL required but unavailable: " + reason, pytrace=False)
    pytest.skip("PostgreSQL tests need FINANCE_TRACKER_TEST_POSTGRES_*: " + reason)


def _connect(dbname):
    import psycopg
    env = os.environ
    return psycopg.connect(
        host=env["FINANCE_TRACKER_TEST_POSTGRES_HOST"], port=env["FINANCE_TRACKER_TEST_POSTGRES_PORT"],
        user=env["FINANCE_TRACKER_TEST_POSTGRES_USER"], password=env["FINANCE_TRACKER_TEST_POSTGRES_PASSWORD"],
        dbname=dbname, autocommit=True, connect_timeout=5,
    )


@pytest.fixture(scope="session")
def maintenance():
    missing = [n for n in NAMES if not os.environ.get("FINANCE_TRACKER_TEST_POSTGRES_" + n)]
    if missing:
        _unavailable("missing " + ", ".join(missing))
    name = os.environ.get("FINANCE_TRACKER_TEST_POSTGRES_DATABASE", "postgres")
    try:
        _connect(name).close()
    except Exception as error:  # noqa: BLE001 - any failure means unreachable
        _unavailable(type(error).__name__)
    return name


@pytest.fixture
def make_db(maintenance):
    created = []

    def make(template=None):
        name = "ft_t003_" + uuid.uuid4().hex[:12]
        copy = f' TEMPLATE "{template}"' if template else ""
        with _connect(maintenance) as connection:
            connection.execute(f'CREATE DATABASE "{name}"{copy}')
        created.append(name)
        return name
    yield make
    with _connect(maintenance) as connection:
        for name in created:
            connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _run_pg(cwd, db, script, *, success=True, timeout=120):
    env = {k: v for k, v in os.environ.items() if k.startswith("FINANCE_TRACKER_TEST_POSTGRES_")}
    env.update(
        PATH=os.environ["PATH"], FT_PG_DB=db, DJANGO_SETTINGS_MODULE="pg_settings",
        PYTHONPATH=os.pathsep.join([str(ROOT / "src"), str(Path(__file__).parent)]),
    )
    result = subprocess.run([sys.executable, "-c", script], env=env, cwd=cwd,
                            capture_output=True, text=True, timeout=timeout)
    if success:
        assert result.returncode == 0, result.stdout + result.stderr
    return result


@pytest.fixture
def run_pg(tmp_path):
    return partial(_run_pg, tmp_path)


@pytest.fixture(scope="session")
def migrated_template(maintenance, tmp_path_factory):
    """Migrated once; `migrated` copies it. Never connect to it: CREATE DATABASE refuses a busy source."""
    name = "ft_t003_" + uuid.uuid4().hex[:12]
    with _connect(maintenance) as connection:
        connection.execute(f'CREATE DATABASE "{name}"')
    try:
        _run_pg(tmp_path_factory.mktemp("template"), name,
                "import django; django.setup()\nfrom django.core.management import call_command\n"
                "call_command('migrate', interactive=False, verbosity=0)")
        yield name
    finally:
        with _connect(maintenance) as connection:
            connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def migrated(make_db, migrated_template):
    return make_db(migrated_template)


@pytest.fixture
def recovery_tools():
    missing = [tool for tool in ("pg_dump", "pg_restore", "gpg") if not shutil.which(tool)]
    if missing:
        _unavailable("missing tool " + ", ".join(missing))


@pytest.fixture
def derived_cleanup(recovery_tools, maintenance, make_db):
    """Databases and roles that recovery derives from a disposable database share its name prefix."""
    prefixes = []
    yield prefixes.append
    with _connect(maintenance) as connection:
        for prefix in prefixes:
            for (name,) in connection.execute(
                    "SELECT datname FROM pg_database WHERE starts_with(datname, %s)", [prefix]).fetchall():
                connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
            for (name,) in connection.execute(
                    "SELECT rolname FROM pg_roles WHERE starts_with(rolname, %s)", [prefix]).fetchall():
                connection.execute(f'DROP ROLE "{name}"')


@pytest.fixture
def live(migrated, derived_cleanup):
    derived_cleanup(migrated)
    return migrated
