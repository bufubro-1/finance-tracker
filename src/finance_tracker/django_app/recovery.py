"""Operator backup, validated restore and undo for PostgreSQL (FR-029, FR-030); never reachable from the web."""

from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from threading import Event

from django.contrib.sessions.models import Session
from django.db import connection
from django.db.migrations.loader import MigrationLoader
import psycopg
from psycopg.sql import SQL, Identifier, Literal

from .identity.models import AdminEnrollmentCode, Invitation
from .models import ReportSchedule
from .services import utc_now

FORMAT_VERSION = 1
MAINTENANCE_DATABASE = "postgres"
# Digests hash text output, so a server, role or database default must not change it.
# row_security=off makes a filtered table an error instead of a silently partial backup.
SESSION_OPTIONS = " ".join("-c " + setting for setting in (
    "DateStyle=ISO,YMD", "IntervalStyle=postgres", "TimeZone=UTC", "bytea_output=hex", "extra_float_digits=1",
    "search_path=pg_catalog", "row_security=off", "default_transaction_read_only=off",
    "statement_timeout=0", "idle_in_transaction_session_timeout=0",
))
# Explicit key stretching: without an agent gpg falls back to a weak iteration count.
GPG = ("gpg", "--batch", "--quiet", "--no-autostart", "--pinentry-mode", "loopback")
GPG_ENCRYPT = ("--s2k-mode", "3", "--s2k-digest-algo", "SHA512", "--s2k-count", "65011712",
               "--cipher-algo", "AES256", "--symmetric")
# What a restore or its undo changes on purpose, see _expire_access.
EXPIRED_TABLES = tuple(model._meta.db_table for model in (Session, AdminEnrollmentCode, Invitation, ReportSchedule))
LIVE_CHANGED = "Live data changed during the restore, so it was not replaced. Stop the application and retry."


class RecoveryError(Exception):
    """A fixed operator message; never tool output, SQL, secrets or their paths."""


@dataclass(frozen=True)
class RestoreResult:
    created_at: datetime
    previous_database: str | None = None
    safety_backup: Path | None = None


def _redacted(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except psycopg.errors.ObjectInUse:
            raise RecoveryError("Another session is still connected. Stop the application and retry.") from None
        except psycopg.Error:
            raise RecoveryError(
                "A PostgreSQL step failed. Check the connection, the operator role's ownership and CREATEDB "
                "privilege, and the server log.") from None
        except OSError:
            raise RecoveryError(
                "A file or tool step failed. Check that pg_dump, pg_restore and gpg are installed, and check "
                "directory access and free disk space.") from None
    return wrapper


def _connect(database, **options):
    config = connection.settings_dict
    return psycopg.connect(
        host=config["HOST"] or None, port=config["PORT"] or None, user=config["USER"] or None,
        password=config["PASSWORD"] or None, dbname=database, client_encoding="UTF8", connect_timeout=10,
        options=SESSION_OPTIONS, **options,
    )


def _maintenance():
    return _connect(MAINTENANCE_DATABASE, autocommit=True)


def _snapshot(database):
    conn = _connect(database)
    conn.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
    return conn


def _live_database():
    if connection.vendor != "postgresql":
        raise RecoveryError("Backup and restore requires PostgreSQL.")
    name = connection.settings_dict["NAME"]
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", name) or name == MAINTENANCE_DATABASE:
        raise RecoveryError("The configured database name is not supported by this tool.")
    return name


def _derived_name(live, kind, stamp):
    """At most 63 bytes; a shortened live name carries a hash so two live databases never share one."""
    suffix = f"_{kind}_{stamp}"
    room = 63 - len(suffix)
    if len(live) > room:
        live = live[:room - 9] + "_" + hashlib.sha256(live.encode()).hexdigest()[:8]
    return live + suffix


def _stamp(instant):
    return instant.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S")


def _private_directory(directory):
    try:
        path = Path(directory).resolve(strict=True)
        info = path.stat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError
    except (OSError, ValueError, RuntimeError):
        raise RecoveryError("Backups need an existing private directory: owned by you, mode 0700.") from None
    return path


def _child_env(**extra):
    return {k: v for k, v in os.environ.items() if not k.startswith(("FINANCE_TRACKER_", "PG"))} | extra


def _postgres_env():
    return _child_env(PGPASSWORD=connection.settings_dict["PASSWORD"], PGCONNECT_TIMEOUT="10")


def _postgres_tool(tool, database, *options):
    config = connection.settings_dict
    target = (("--host", config["HOST"]), ("--port", config["PORT"]), ("--username", config["USER"]))
    return [tool, *options, "--no-password", *(f"{name}={value}" for name, value in target if value),
            f"--dbname={database}"]


def _server_major():
    """The server's major version, after checking that both client tools match it."""
    with _maintenance() as admin:
        major = admin.info.server_version // 10000
    for tool in ("pg_dump", "pg_restore"):
        with subprocess.Popen([tool, "--version"], env=_postgres_env(), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as process:
            found = re.search(r"\(PostgreSQL\) (\d+)", process.communicate()[0])
        if process.returncode or not found or int(found[1]) != major:
            raise RecoveryError("pg_dump and pg_restore must have the same major version as the server.")
    return major


@contextmanager
def _gpg(passphrase, *options):
    """Arguments and keywords for one gpg child; the passphrase only travels through a pipe."""
    read_end, write_end = os.pipe()
    try:
        with os.fdopen(write_end, "wb") as stream:
            stream.write(passphrase.encode() + b"\n")
        with tempfile.TemporaryDirectory() as home:
            yield ([*GPG, "--homedir", home, "--passphrase-fd", str(read_end), *options],
                   {"env": _child_env(), "pass_fds": (read_end,), "stderr": subprocess.DEVNULL})
    finally:
        os.close(read_end)


@contextmanager
def _decryption(archive, passphrase):
    """One gpg child that decrypts the archive, plus a check to call once it has exited."""
    archive.seek(0)
    with tempfile.TemporaryFile() as status:
        with _gpg(passphrase, "--status-fd", str(status.fileno()), "--decrypt") as (command, keywords):
            keywords["pass_fds"] += (status.fileno(),)

            def proven():
                """gpg also exits 0 for a file nobody encrypted: require exactly one intact decrypted message."""
                status.seek(0)
                words = [line.split()[1] for line in status if line.startswith(b"[GNUPG:] ")]
                return [word for word in words if word in (
                    b"BEGIN_DECRYPTION", b"PLAINTEXT", b"DECRYPTION_OKAY", b"END_DECRYPTION")] == [
                    b"BEGIN_DECRYPTION", b"PLAINTEXT", b"DECRYPTION_OKAY", b"END_DECRYPTION"]

            yield command, keywords | {"stdin": archive}, proven


def _pipe(first, second):
    """Run first | second and return both exit codes; leaving the blocks closes the pipe and waits."""
    with subprocess.Popen(first[0], stdout=subprocess.PIPE, **first[1]) as source:
        with subprocess.Popen(second[0], stdin=source.stdout, **second[1]) as sink:
            source.stdout.close()  # so that source sees a broken pipe if sink stops early
    return source.returncode, sink.returncode


def _contents(conn):
    """Applied migrations plus row count and SHA-256 of every table, inside the caller's transaction."""
    names = [name for (name,) in conn.execute(
        "SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'")]
    tables = {}
    for name in sorted(names):
        digest, rows = hashlib.sha256(), 0
        with conn.cursor(name="finance_tracker_recovery") as cursor:
            cursor.itersize = 2000
            cursor.execute(SQL('SELECT (r.*)::text FROM public.{} r ORDER BY (r.*)::text COLLATE "C"').format(
                Identifier(name)))
            for (text,) in cursor:
                row = text.encode()
                digest.update(len(row).to_bytes(8) + row)
                rows += 1
        tables[name] = {"rows": rows, "sha256": digest.hexdigest()}
    migrations = []
    if "django_migrations" in tables:
        migrations = sorted(map(list, conn.execute("SELECT app, name FROM public.django_migrations")))
    return {"migrations": migrations, "tables": tables}


def _read(database):
    with _snapshot(database) as conn:
        return _contents(conn)


def _create_like(live, name):
    """An empty database with live's owner, encoding and locale."""
    with _maintenance() as admin:
        owner, encoding, provider, collate, ctype, locale, rules, limit = admin.execute(
            "SELECT pg_get_userbyid(datdba), pg_encoding_to_char(encoding), datlocprovider, datcollate, datctype,"
            " datlocale, daticurules, datconnlimit FROM pg_database WHERE datname = %s",
            [live]).fetchone()
        statement = SQL("CREATE DATABASE {} TEMPLATE template0 OWNER {} ENCODING {} LC_COLLATE {} LC_CTYPE {}"
                        " CONNECTION LIMIT {} LOCALE_PROVIDER ").format(
            Identifier(name), Identifier(owner), *map(Literal, (encoding, collate, ctype, limit)))
        statement += SQL({"c": "libc", "i": "icu", "b": "builtin"}[provider])
        if locale is not None:
            statement += SQL({"i": " ICU_LOCALE {}", "b": " BUILTIN_LOCALE {}"}[provider]).format(Literal(locale))
        if rules is not None:
            statement += SQL(" ICU_RULES {}").format(Literal(rules))
        admin.execute(statement)


def _copy_grants(live, name):
    """pg_dump omits database-level grants; without them a closed database would reopen to PUBLIC."""
    database = Identifier(name)
    with _maintenance() as admin, admin.transaction():
        if admin.execute("SELECT datacl IS NOT NULL FROM pg_database WHERE datname = %s", [live]).fetchone()[0]:
            admin.execute(SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(database))
        for grantee, privilege, grantable in admin.execute(
                "SELECT CASE WHEN grantee <> 0 THEN pg_get_userbyid(grantee) END, privilege_type, is_grantable"
                " FROM pg_database, aclexplode(datacl) WHERE datname = %s", [live]).fetchall():
            admin.execute(SQL("GRANT {} ON DATABASE {} TO {}{}").format(
                SQL(privilege), database, Identifier(grantee) if grantee else SQL("PUBLIC"),
                SQL(" WITH GRANT OPTION" if grantable else "")))


def _copy_settings(live, name):
    """pg_dump also omits ALTER DATABASE ... SET values."""
    database = Identifier(name)
    with _maintenance() as admin, admin.transaction():
        for role, setting in admin.execute(
                "SELECT CASE WHEN setrole <> 0 THEN pg_get_userbyid(setrole) END, unnest(setconfig)"
                " FROM pg_db_role_setting JOIN pg_database d ON d.oid = setdatabase WHERE datname = %s", [live]).fetchall():
            key, value = setting.split("=", 1)
            # FROM CURRENT keeps list values such as search_path exactly as they are stored.
            admin.execute("SELECT set_config(%s, %s, true)", [key, value])
            target = (SQL("ROLE {} IN DATABASE {}").format(Identifier(role), database) if role
                      else SQL("DATABASE {}").format(database))
            admin.execute(SQL("ALTER {} SET {} FROM CURRENT").format(target, Identifier(*key.split("."))))


@contextmanager
def _candidate(live, name, archive, manifest, passphrase):
    """A new database restored from the archive and proven equal to the manifest; dropped on exit.

    Yields an event: while it is set, the database is live or must be kept.
    """
    undecryptable = "The backup could not be decrypted: wrong passphrase or damaged file."
    with _decryption(archive, passphrase) as (command, keywords, proven):
        with subprocess.Popen(command, stdout=subprocess.DEVNULL, **keywords) as process:
            pass
        if process.returncode or not proven():
            raise RecoveryError(undecryptable)
    _create_like(live, name)
    swapped, failure = Event(), None
    try:
        _copy_grants(live, name)
        with _decryption(archive, passphrase) as (command, keywords, proven):
            codes = _pipe((command, keywords),
                          (_postgres_tool("pg_restore", name, "--exit-on-error"),
                           {"env": _postgres_env(), "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}))
            # An early pg_restore exit also breaks gpg's pipe, so it is reported first.
            if codes[1]:
                raise RecoveryError("pg_restore failed: a database role or privilege may be missing on this server.")
            # The file could have changed since the first pass, so this pass has to prove itself again.
            if codes[0] or not proven():
                raise RecoveryError(undecryptable)
        if _read(name) != {key: manifest[key] for key in ("migrations", "tables")}:
            raise RecoveryError("The restored content differs from the manifest.")
        yield swapped
    except BaseException as error:
        failure = error
        raise
    finally:
        try:
            if not swapped.is_set():
                # IF EXISTS: a swap can commit although its connection then fails.
                with _maintenance() as admin:
                    admin.execute(SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(Identifier(name)))
        except psycopg.Error:
            cause = f"{failure} " if isinstance(failure, RecoveryError) else ""
            raise RecoveryError(f"{cause}Temporary database {name} could not be removed; if it exists, drop it by hand.") from None


def _new_file(path, created):
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    created.append(path)
    return os.fdopen(descriptor, "w+b")


def _manifest_path(path):
    return path.with_name(path.name + ".json")


@_redacted
def create_backup(directory, *, passphrase, clock=utc_now):
    """Write an encrypted dump and its manifest, prove that it restores, then publish both files."""
    live = _live_database()
    directory = _private_directory(directory)
    major = _server_major()
    now = clock()
    path = directory / f"finance-tracker-{_stamp(now)}.dump.gpg"
    created = []
    try:
        try:
            # Holding both exclusive partial names reserves the final names against another run.
            targets = [(_new_file(target.with_name(target.name + ".partial"), created), target)
                       for target in (_manifest_path(path), path)]
            if any(target.exists() for _, target in targets):
                raise FileExistsError
        except FileExistsError:
            raise RecoveryError("A backup with this time already exists; nothing was overwritten.") from None
        (sidecar, _), (archive, _) = targets
        with sidecar, archive:
            with _snapshot(live) as conn:
                snapshot = conn.execute("SELECT pg_export_snapshot()").fetchone()[0]
                contents = _contents(conn)
                with _gpg(passphrase, *GPG_ENCRYPT) as (command, keywords):
                    codes = _pipe(
                        (_postgres_tool("pg_dump", live, "--format=custom", f"--snapshot={snapshot}",
                                        "--lock-wait-timeout=60s"),
                         {"env": _postgres_env(), "stdin": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}),
                        (command, keywords | {"stdout": archive}))
            if any(codes):
                raise RecoveryError("pg_dump or gpg failed; no backup was kept.")
            archive.seek(0)
            manifest = {
                "format_version": FORMAT_VERSION, "created_at": now.astimezone(timezone.utc).isoformat(),
                "server_major": major, "archive_sha256": hashlib.file_digest(archive, "sha256").hexdigest(),
                **contents,
            }
            sidecar.write(json.dumps(manifest, indent=1).encode())
            sidecar.flush()
            for stream in (sidecar, archive):
                os.fsync(stream.fileno())
            with _candidate(live, _derived_name(live, "scratch", _stamp(now)), archive, manifest, passphrase):
                pass
        # The dump is published last, so a dump without its manifest never appears.
        for _, target in targets:
            created.append(target)
            target.with_name(target.name + ".partial").rename(target)
        descriptor = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except BaseException:
        for leftover in created:
            leftover.unlink(missing_ok=True)
        raise
    return path


def _read_manifest(path, archive, major):
    try:
        manifest = json.loads(_manifest_path(path).read_bytes())
        if manifest["format_version"] != FORMAT_VERSION:
            raise ValueError
        expected, server_major, migrations, _ = (manifest[key] for key in (
            "archive_sha256", "server_major", "migrations", "tables"))
        # Unauthenticated text that reaches the operator's terminal: only a real instant may pass.
        manifest["created_at"] = datetime.fromisoformat(manifest["created_at"])
        if manifest["created_at"].tzinfo is None:
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        raise RecoveryError("The backup manifest is missing or not supported.") from None
    if hashlib.file_digest(archive, "sha256").hexdigest() != expected:
        raise RecoveryError("The backup file does not match its manifest.")
    if server_major != major:
        raise RecoveryError("The backup comes from another PostgreSQL major version.")
    if migrations != sorted(map(list, MigrationLoader(None).disk_migrations)):
        raise RecoveryError("The backup's migrations differ from this version of the application.")
    return manifest


def _require_confirmation(live, confirm):
    if confirm != live:
        raise RecoveryError("Confirm with the exact name of the live database.")


def _refuse_sessions(*databases):
    connection.close()  # this process must not count as a writer or block the rename
    with _maintenance() as admin:
        # A limited role sees NULL for foreign sessions; counting those errs on the refusing side.
        if admin.execute("SELECT 1 FROM pg_stat_activity WHERE datname = ANY(%s)"
                         " AND backend_type IS DISTINCT FROM 'autovacuum worker'", [list(databases)]).fetchone():
            raise RecoveryError("Another session is still connected. Stop the application and retry.")


def _expire_access(database, now):
    """Old sessions, enrollment codes and open invitations must not come back to life; schedules wait for the operator."""
    with _connect(database) as conn:
        for name in EXPIRED_TABLES:
            table = SQL("public.{}").format(Identifier(name))
            # A kept database can be older than this code, or empty.
            if conn.execute("SELECT to_regclass(%s)", [table.as_string()]).fetchone()[0] is None:
                continue
            if name == Invitation._meta.db_table:
                conn.execute(SQL("UPDATE {} SET revoked_at = %s WHERE used_at IS NULL AND revoked_at IS NULL").format(
                    table), [now])
            elif name == ReportSchedule._meta.db_table:
                conn.execute(SQL("UPDATE {} SET paused_at = %s WHERE paused_at IS NULL").format(table), [now])
            else:
                conn.execute(SQL("DELETE FROM {}").format(table))


def _swap(live, incoming, outgoing):
    """Both renames commit together; PostgreSQL refuses them while anyone else is connected."""
    with _maintenance() as admin, admin.transaction():
        for old, new in ((live, outgoing), (incoming, live)):
            admin.execute(SQL("ALTER DATABASE {} RENAME TO {}").format(Identifier(old), Identifier(new)))


def _exists(database):
    with _maintenance() as admin:
        return bool(admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", [database]).fetchone())


def _attempt_swap(live, incoming, outgoing):
    """(swapped, error): a commit can succeed although the call fails, so the catalog decides; None is unknown.

    Only a committed rename consumes the incoming name; the outgoing name may have been taken before. Both are
    checked, because an overlapping run can consume the incoming name too.
    """
    try:
        _swap(live, incoming, outgoing)
        return True, None
    except BaseException as error:
        try:
            with suppress(psycopg.Error):
                _connect(live).close()  # waits for a rename that the server is still committing
            return not _exists(incoming) and _exists(outgoing), error
        except BaseException:
            return None, error


def _reverse_late_writes(live, candidate, previous, saved, manifest, kept, swapped):
    """A write committed just before the rename exists only in the previous database: put that one back."""
    try:
        if _read(previous) == saved:
            return
    except BaseException:
        raise RecoveryError(
            f"The backup is live, but the previous database could not be checked for late writes. {kept}") from None
    swapped_back, _ = _attempt_swap(live, previous, candidate)
    if swapped_back is None:
        raise RecoveryError(
            f"Live data changed during the restore and the outcome of swapping back is unknown. If {previous} still "
            f"exists, it holds the late writes and {live} holds the restored backup; otherwise {live} holds the late "
            f"writes and {candidate} the restored backup. {kept}") from None
    if not swapped_back:
        raise RecoveryError(
            f"Live data changed during the restore and swapping back failed. {previous} holds the late writes, "
            f"{live} holds the restored backup. {kept}") from None
    try:
        unused = _business(_read(candidate)["tables"]) == _business(manifest["tables"])
    except BaseException:
        unused = False
    if not unused:
        raise RecoveryError(f"{LIVE_CHANGED} The restored database may also hold new writes and is kept: {candidate}")
    swapped.clear()
    raise RecoveryError(LIVE_CHANGED)


def _business(tables):
    return {name: value for name, value in tables.items() if name not in EXPIRED_TABLES}


@_redacted
def restore_backup(path, *, passphrase, safety_directory=None, confirm=None, clock=utc_now):
    """Validate a backup in a separate database; only with confirm, put it in place of live."""
    live = _live_database()
    if confirm is not None:
        _require_confirmation(live, confirm)
        if safety_directory is None:
            raise RecoveryError("A confirmed restore needs a safety directory.")
        safety_directory = _private_directory(safety_directory)
        _refuse_sessions(live)
    major = _server_major()
    now = clock()
    path = Path(path)
    try:
        archive = path.open("rb")
    except OSError:
        raise RecoveryError("The backup file cannot be read.") from None
    with archive:
        manifest = _read_manifest(path, archive, major)
        candidate = _derived_name(live, "candidate", _stamp(now))
        with _candidate(live, candidate, archive, manifest, passphrase) as swapped:
            _copy_settings(live, candidate)
            if confirm is None:
                return RestoreResult(manifest["created_at"])
            safety = create_backup(safety_directory, passphrase=passphrase, clock=clock)
            _expire_access(candidate, now)
            # The application holds no idle connection, so a running writer only shows in the data.
            saved = json.loads(_manifest_path(safety).read_bytes())
            saved = {key: saved[key] for key in ("migrations", "tables")}
            if _read(live) != saved:
                raise RecoveryError(LIVE_CHANGED)
            previous = _derived_name(live, "before", _stamp(now))
            kept = f"Previous database: {previous}. Safety backup: {safety}"
            done, error = _attempt_swap(live, candidate, previous)
            if done is None:
                swapped.set()  # keep the candidate: whether its name still exists is the operator's only evidence
                raise RecoveryError(
                    f"The outcome of the swap is unknown. If {candidate} still exists, {live} is unchanged and "
                    f"{candidate} can be deleted. Otherwise the backup is live as {live}, was not checked for late "
                    f"writes, and the data from before is in {previous}. Safety backup: {safety}") from None
            if not done:
                raise error
            swapped.set()
            _reverse_late_writes(live, candidate, previous, saved, manifest, kept, swapped)
    return RestoreResult(manifest["created_at"], previous, safety)


@_redacted
def undo_restore(previous_database, *, confirm, clock=utc_now):
    """Put a kept database back, without its old access; returns the name under which the undone one is kept."""
    live = _live_database()
    stamp = previous_database[-14:]
    if not re.fullmatch(r"[0-9]{14}", stamp) or previous_database not in (
            _derived_name(live, "before", stamp), _derived_name(live, "undone", stamp)):
        raise RecoveryError("This is not a database kept by a restore of the live database.")
    _require_confirmation(live, confirm)
    if not _exists(previous_database):
        raise RecoveryError("The kept database does not exist.")
    _refuse_sessions(live, previous_database)
    now = clock()
    _expire_access(previous_database, now)
    undone = _derived_name(live, "undone", _stamp(now))
    done, error = _attempt_swap(live, previous_database, undone)
    if done is None:
        raise RecoveryError(
            f"The outcome of the swap is unknown. If {previous_database} still exists, {live} is unchanged. "
            f"Otherwise it is live again as {live}, and the undone database is {undone}.") from None
    if not done:
        raise error
    return undone
