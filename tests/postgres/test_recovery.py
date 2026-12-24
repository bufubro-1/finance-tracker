"""TASK-007A and TASK-007B: encrypted backup, validated restore and undo (TC-029/030/034/046, recovery part of TC-068)."""

import pytest

from test_postgres import PRELUDE

RECOVERY = PRELUDE + r'''
import hashlib, io, json, os, stat, subprocess, sys, traceback
from datetime import time, timedelta
from pathlib import Path
import psycopg
from django.contrib.sessions.models import Session
from django.core.management import call_command, CommandError
from finance_tracker.django_app import recovery
from finance_tracker.django_app.financial_profile import save_profile
from finance_tracker.django_app.goals import create_goal, set_goal_accounts
from finance_tracker.django_app.identity.models import AdminCredential, AdminEnrollmentCode, Invitation
from finance_tracker.django_app.models import (
    Asset, FinancialProfile, GoalAccountLink, JobOccurrence, MonthlyReport, MovementConfirmation, Notification, PriceObservation, RecurringOccurrence,
    ReportSchedule, SavingsMovement, SnapshotLine, WealthSnapshot)
from finance_tracker.django_app.recovery import RecoveryError, create_backup, restore_backup, undo_restore
from finance_tracker.django_app.reports import generate_report, report_detail
from finance_tracker.django_app.schedule import resume_schedules, run_due_reports, save_schedule
from finance_tracker.django_app.services import (
    capture_snapshots, compare_snapshots, confirm_interval, create_recurring_flow, record_money_flow, record_price,
    resolve_due_occurrences)

PASS = "synthetic-backup-passphrase-7A"
LOGIN = secrets.token_urlsafe(24)
DB = connection.settings_dict
LIVE = DB["NAME"]
T0 = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)  # a Sunday
T1 = T0 + timedelta(days=1)
def at(day_offset=0, seconds=0): return lambda: T1 + timedelta(days=day_offset, seconds=seconds)
def folder(name):
    path = Path.cwd() / name
    path.mkdir(mode=0o700)
    return path
OUT, SAFE = folder("out"), folder("safe")
def connect(db="postgres"):
    return psycopg.connect(host=DB["HOST"], port=DB["PORT"], user=DB["USER"], password=DB["PASSWORD"],
                           dbname=db, autocommit=True)
def content(db=None):
    """Independent of the code under test: every public table with its sorted row texts."""
    with connect(db or LIVE) as c:
        names = [r[0] for r in c.execute("select tablename from pg_tables where schemaname='public'")]
        return {n: sorted(r[0] for r in c.execute(f'select (x.*)::text from public."{n}" x')) for n in names}
def derived():
    """Every other database whose name starts like the live one."""
    with connect() as c:
        return sorted(r[0] for r in c.execute(
            "select datname from pg_database where starts_with(datname, %s) and datname <> %s", [LIVE[:20], LIVE]))
def backup(seconds=0, directory=OUT): return create_backup(directory, passphrase=PASS, clock=at(0, seconds))
def restore(path, seconds=100, **kw):
    kw = {"safety_directory": SAFE, "confirm": LIVE} | kw
    return restore_backup(path, passphrase=PASS, clock=at(0, seconds), **kw)
def seed():
    """Two owners with cash, gold, prices, movements, one posted recurring flow and its notification,
    two saved points of wealth with a confirmed interval between them, one goal with a linked account, a profile, a report of November and the schedule that found it.
    Beside them a suspended User and an Admin with one security key."""
    owners = [user("a"), user("b")]
    for n, owner in enumerate(owners):
        set_reporting_currency(owner, "USD")
        cash = create_savings_account(owner, name="Nakit", unit="USD", opening_balance=f"{100 + n}.00",
                                      submission_key=uuid4(), clock=lambda: T0).account
        create_savings_account(owner, name="Altın", unit="gold", opening_balance=f"{n + 2}.5",
                               submission_key=uuid4(), clock=lambda: T0)
        gold = Asset.objects.get(owner=owner, kind="gold")
        record_price(owner, asset_id=gold.pk, expected_latest_id=0, unit_price="150.25", effective_date=T0.date(),
                     submission_key=uuid4(), clock=lambda: T0)
        record_money_flow(owner, account_id=cash.pk, expected_version=1, direction="add", amount="7.00",
                          submission_key=uuid4(), clock=lambda: T0)
        create_recurring_flow(owner, account_id=cash.pk, name="Haftalık", direction="add", amount="25.00", weekday=1,
                              month_day=None, start_date=T0.date(), submission_key=uuid4(), clock=lambda: T0)
        capture_snapshots(owner, clock=lambda: T0)
        resolve_due_occurrences(owner, clock=at())
        capture_snapshots(owner, clock=at())
        interval = {"start": T0.date(), "end": T1.date(), "clock": at()}
        confirm_interval(owner, expected_digest=compare_snapshots(owner, **interval)["digest"], **interval)
        goal = create_goal(owner, name="Tatil", target="500.00", target_date=date(2027, 6, 1), submission_key=uuid4(),
                           clock=at()).goal
        set_goal_accounts(owner, goal_id=goal.pk, expected_version=1, account_ids=[cash.pk], clock=at())
        save_profile(owner, expected_version=0, income="1000.00", expenses="" if n else "0", clock=at())
        generate_report(owner, period_start=date(2026, 11, 1), expected_latest_id=0, clock=at())
        save_schedule(owner, expected_version=0, enabled=True, month_day=21, at=time(9), clock=lambda: T0)
    assert run_due_reports(clock=at())["done"] == JobOccurrence.objects.count() == 2
    assert (WealthSnapshot.objects.count(), SnapshotLine.objects.count(), MovementConfirmation.objects.count()) == (4, 8, 2)
    assert GoalAccountLink.objects.filter(released_at=None).count() == FinancialProfile.objects.count() == MonthlyReport.objects.count() == 2
    assert Notification.objects.count() == 2 and SavingsMovement.objects.count() == 4
    User.objects.create_user("suspended@example.invalid", LOGIN, is_active=False, email_verified=True)
    admin = User.objects.create_user("admin@example.invalid", LOGIN, is_staff=True)
    AdminCredential.objects.create(user=admin, credential_id="synthetic-key", public_key=b"x", created_at=T0)
    connections.close_all()
    return owners
ACCESS = {"django_session", "identity_adminenrollmentcode", "identity_invitation", "django_app_reportschedule"}  # changed on purpose
def schedules():
    rows = [(s.owner_id, s.enabled, s.month_day, s.at, s.active_from, s.version, s.paused_at) for s in ReportSchedule.objects.order_by("pk")]
    connections.close_all()
    return rows
def paused(rows, when): return [(*row[:-1], when()) for row in rows]
def business(rows): return {name: value for name, value in rows.items() if name not in ACCESS}
def add_row(key, db=None):
    with connect(db or LIVE) as c:
        c.execute("insert into identity_auththrottle (key, window_start, count) values (%s, now(), 1)", [key])
def has_row(key, db=None): return any(key in row for row in content(db)["identity_auththrottle"])
def totals(owners, clock=at()):
    result = [recorded_accounts(o, clock=clock) for o in owners]
    connections.close_all()
    return [[(card["id"], card["minor"]) for card in r["accounts"]] for r in result]
def rejected(fn, text, *, kept=()):
    """Fixed message, live content unchanged, no leftover database."""
    before = content()
    error = rejects(fn, RecoveryError, text)
    assert content() == before
    assert derived() == sorted(kept), derived()
    return error
'''


@pytest.fixture
def recover(live, run_pg):
    return lambda script: run_pg(live, RECOVERY + script, timeout=300)


def test_backup_validate_restore_and_undo_round_trip(recover):
    recover(r'''
owners = seed()
now = T1
def invitation(email, **kw):
    return Invitation.objects.create(email=email, token_hash=secrets.token_hex(32), created_at=now,
                                     expires_at=now + timedelta(days=7), **kw)
invitation("open@example.invalid")
invitation("used@example.invalid", used_at=now, accepted_user=owners[0])
invitation("revoked@example.invalid", revoked_at=T0)
AdminEnrollmentCode.objects.create(user=owners[1], code_hash="0" * 64, expires_at=now)
Session.objects.create(session_key="synthetic", session_data="x", expire_date=now + timedelta(days=1))
connections.close_all()
saved, saved_totals, plans = content(), totals(owners), schedules()
assert [row[-1] for row in plans] == [None, None]

path = backup()
manifest_path = Path(str(path) + ".json")
assert sorted(p.name for p in OUT.iterdir()) == sorted([path.name, manifest_path.name])
assert all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in OUT.iterdir())
assert derived() == []
manifest = json.loads(manifest_path.read_text())
assert manifest["archive_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
assert {n: t["rows"] for n, t in manifest["tables"].items()} == {n: len(rows) for n, rows in saved.items()}
assert ["django_app", "0010_price_observations"] in manifest["migrations"]
for private in ("example.invalid", "Nakit", "150.25", "Haftal"):
    assert private not in manifest_path.read_text() and private.encode() not in path.read_bytes()

# Validation alone changes nothing.
result = restore_backup(path, passphrase=PASS, clock=at(0, 50))
assert result.previous_database is None and result.safety_backup is None
assert content() == saved and derived() == []

create_savings_account(owners[0], name="Sonradan", unit="USD", opening_balance="1.00", submission_key=uuid4(), clock=at())
connections.close_all()
later = content()
assert later != saved

result = restore(path)
assert derived() == [result.previous_database] and result.previous_database.startswith(LIVE + "_before_")
assert content(result.previous_database) == later
assert result.safety_backup.parent == SAFE and len(list(SAFE.iterdir())) == 2
restored = content()
assert business(restored) == business(saved)
assert restored["django_session"] == [] and restored["identity_adminenrollmentcode"] == []
invitations = {i.email.split("@")[0]: i for i in Invitation.objects.all()}
assert invitations["open"].revoked_at is not None and invitations["open"].used_at is None
assert invitations["used"].revoked_at is None and invitations["used"].used_at == now
assert invitations["revoked"].revoked_at == T0
assert totals(owners) == saved_totals
assert schedules() == paused(plans, at(0, 100))
# The saved history is part of the comparison above and still works: 25.00 was added, so nothing is left over.
assert all(saved["django_app_" + name] for name in ("wealthsnapshot", "snapshotline", "movementconfirmation"))
history = compare_snapshots(owners[0], start=T0.date(), end=T1.date(), clock=at())
assert (history["confirmed"], history["change_minor"], history["net_minor"], history["attribution"].residual_minor) == (True, 2500, 2500, 0)
raw_fails("append-only", "DELETE FROM django_app_wealthsnapshot")
# Ids continue after the restored rows and the database-level rules survive.
create_savings_account(owners[1], name="Yeni", unit="USD", opening_balance="1.00", submission_key=uuid4(), clock=at())
raw_fails("append-only", "UPDATE django_app_balanceobservation SET cash_minor = 5")
connections.close_all()
after_restore = content()

undone = undo_restore(result.previous_database, confirm=LIVE, clock=at(0, 200))
assert undone.startswith(LIVE + "_undone_") and derived() == [undone]
assert business(content()) == business(later) and content(undone) == after_restore
assert schedules() == paused(plans, at(0, 200))
# Undo must not bring the ended sessions, the code or the open invitation back to life either.
assert later["django_session"] and later["identity_adminenrollmentcode"]
assert content()["django_session"] == [] and content()["identity_adminenrollmentcode"] == []
invitations = {i.email.split("@")[0]: i for i in Invitation.objects.all()}
assert invitations["open"].revoked_at is not None and invitations["used"].revoked_at is None
connections.close_all()
# The safety backup is itself a restorable backup of the pre-restore data.
restore_backup(result.safety_backup, passphrase=PASS, clock=at(0, 300))
''')


def test_backup_during_writes_matches_one_snapshot(recover):
    recover(r'''
owners = seed()
writer_box, stop = [], threading.Event()
def write():
    try:
        with connect(LIVE) as c:
            n = 0
            while not stop.is_set():
                n += 1
                c.execute("insert into identity_auththrottle (key, window_start, count) values (%s, now(), 1)", [f"w{n}"])
            writer_box.append(n)
    except Exception as error:
        writer_box.append(error)
real_popen = subprocess.Popen
marked = []
def popen(args, **kw):
    # Deterministic: this row commits after the digests are read and before pg_dump starts.
    if args[0] == "pg_dump" and "--version" not in args and not marked:
        marked.append(True)
        with connect(LIVE) as c:
            c.execute("insert into identity_auththrottle (key, window_start, count) values ('late', now(), 1)")
    return real_popen(args, **kw)
thread = threading.Thread(target=write); thread.start()
try:
    with patch("subprocess.Popen", popen):
        path = backup()  # verification inside compares the restored copy with the manifest
finally:
    stop.set(); thread.join()
assert marked and isinstance(writer_box[0], int) and writer_box[0] > 10, writer_box
rows = json.loads(Path(str(path) + ".json").read_text())["tables"]["identity_auththrottle"]["rows"]
assert rows < len(content()["identity_auththrottle"])
restore(path)
restored = content()["identity_auththrottle"]
assert len(restored) == rows and not any("late" in row for row in restored)
''')


def test_bad_candidates_are_rejected_and_live_stays(recover):
    recover(r'''
seed()
path = backup()
manifest = json.loads(Path(str(path) + ".json").read_text())
good = path.read_bytes()
def variant(name, data=good, *, rehash=False, **changes):
    target = OUT / name
    target.write_bytes(data)
    if rehash:
        changes["archive_sha256"] = hashlib.sha256(data).hexdigest()
    Path(str(target) + ".json").write_text(json.dumps(manifest | changes))
    return target
middle = len(good) // 2
flipped = good[:middle] + bytes([good[middle] ^ 1]) + good[middle + 1:]
tail = good[:-1] + bytes([good[-1] ^ 1])  # only the integrity code differs: pg_restore itself succeeds
for n, data in enumerate((flipped, good[:-100], tail, b"")):
    rejected(lambda: restore(variant(f"hash{n}", data)), "does not match its manifest")
    rejected(lambda: restore(variant(f"rehash{n}", data, rehash=True)), "could not be decrypted")
rejected(lambda: restore_backup(path, passphrase="wrong-" + PASS, confirm=LIVE, safety_directory=SAFE, clock=at()),
         "could not be decrypted")
tables = json.loads(json.dumps(manifest["tables"]))
tables["django_app_account"]["rows"] += 1
rejected(lambda: restore(variant("count", tables=tables)), "content differs")
tables = json.loads(json.dumps(manifest["tables"]))
tables["django_app_account"]["sha256"] = "0" * 64
rejected(lambda: restore(variant("digest", tables=tables)), "content differs")
tables.pop("django_app_account")
rejected(lambda: restore(variant("table", tables=tables)), "content differs")
rejected(lambda: restore(variant("older", migrations=manifest["migrations"][:-1])), "migrations")
rejected(lambda: restore(variant("format", format_version=2)), "manifest")
rejected(lambda: restore(variant("major", server_major=16)), "major version")
for n, stamp in enumerate(("2026-12-21T12:00:00", "\x1b[2Jnow", "", 5, None, ["x"])):
    rejected(lambda: restore(variant(f"created{n}", created_at=stamp)), "manifest is missing or not supported")
for n, text in enumerate(("[]", "null", "{", "", '{"format_version": 1}', "\udcff")):
    broken = variant(f"broken{n}")
    Path(str(broken) + ".json").write_text(text, errors="surrogateescape")
    rejected(lambda: restore(broken), "manifest")
Path(str(broken) + ".json").unlink()
rejected(lambda: restore(broken), "manifest")
rejected(lambda: restore(OUT / "missing"), "backup file")
assert list(SAFE.iterdir()) == []
''')


def test_unencrypted_files_are_rejected_before_any_database_exists(recover):
    recover(r'''
seed()
path = backup()
manifest = json.loads(Path(str(path) + ".json").read_text())
home = folder("home")
def gpg(data, *options):
    return subprocess.run(["gpg", "--batch", "--quiet", "--no-autostart", "--homedir", str(home), "--pinentry-mode",
                           "loopback", "--passphrase-file", "pass", *options],
                          input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True).stdout
Path("pass").write_text(PASS)
good = path.read_bytes()
dump = gpg(good, "--decrypt")
assert dump.startswith(b"PGDMP")
stored = gpg(dump, "--store")
assert gpg(stored, "--decrypt") == dump  # gpg itself is satisfied with a file nobody encrypted
create = patch.object(recovery, "_create_like", side_effect=AssertionError("created a database"))
for n, data in enumerate((stored, stored + good, good + stored, good + good)):
    target = OUT / f"stored{n}"
    target.write_bytes(data)
    Path(str(target) + ".json").write_text(json.dumps(
        manifest | {"archive_sha256": hashlib.sha256(data).hexdigest()}))
    for passphrase in (PASS, "wrong-" + PASS):
        with create:
            rejected(lambda: restore_backup(target, passphrase=passphrase, confirm=LIVE, safety_directory=SAFE,
                                            clock=at()), "could not be decrypted")
            rejected(lambda: restore_backup(target, passphrase=passphrase, clock=at()), "could not be decrypted")
''')


def test_backup_of_an_older_schema_works_but_this_code_does_not_restore_it(recover):
    recover(r'''
call_command("migrate", "django_app", "0009", interactive=False, verbosity=0)
connections.close_all()
path = backup()
rejected(lambda: restore(path), "migrations")
rejected(lambda: restore_backup(path, passphrase=PASS, clock=at()), "migrations")
''')


def test_restore_needs_exact_confirmation_and_stopped_writers(recover):
    recover(r'''
seed()
path = backup()
for confirm in ("", LIVE.upper(), LIVE + " ", "postgres"):
    rejected(lambda: restore(path, confirm=confirm), "exact name")
rejected(lambda: restore(path, safety_directory=None), "safety directory")
other = connect(LIVE)
rejected(lambda: restore(path), "still connected")
other.close()
# A write that lands after the safety backup would vanish from live: refuse.
real = recovery.create_backup
def backup_then_write(*args, **kw):
    result = real(*args, **kw)
    with connect(LIVE) as c:
        c.execute("insert into identity_auththrottle (key, window_start, count) values ('late', now(), 1)")
    return result
with patch.object(recovery, "create_backup", backup_then_write):
    rejects(lambda: restore(path), RecoveryError, "changed during the restore")
assert derived() == [] and any("late" in row for row in content()["identity_auththrottle"])
''')


def test_failures_around_the_swap_keep_the_original_live(recover):
    recover(r'''
owners = seed()
path = backup()
create_savings_account(owners[0], name="Sonradan", unit="USD", opening_balance="1.00", submission_key=uuid4(), clock=at())
connections.close_all()
def works():
    assert Account.objects.filter(name="Sonradan").exists()
    connections.close_all()
# The safety backup itself fails, then a step between it and the swap.
with patch.object(recovery, "create_backup", side_effect=RecoveryError("synthetic")):
    rejected(lambda: restore(path), "synthetic"); works()
with patch.object(recovery, "_expire_access", side_effect=psycopg.OperationalError("private detail")):
    error = rejected(lambda: restore(path, 110), "PostgreSQL"); works()
    assert "private detail" not in str(error)
# The first rename succeeds and the second fails: both roll back together.
real_swap = recovery._swap
def broken_swap(live, incoming, outgoing): real_swap(live, incoming + "_missing", outgoing)
with patch.object(recovery, "_swap", broken_swap):
    rejected(lambda: restore(path, 120), "PostgreSQL"); works()
# A session that appears at the last moment.
held = []
def late_session(*args):
    held.append(connect(LIVE))
    real_swap(*args)
with patch.object(recovery, "_swap", late_session):
    rejected(lambda: restore(path, 130), "still connected")
held[0].close(); works()
# An interruption also cleans up.
with patch.object(recovery, "_swap", side_effect=KeyboardInterrupt):
    before = content()
    rejects(lambda: restore(path, 140), KeyboardInterrupt)
    assert content() == before and derived() == []

# Losing the maintenance connection right after the swap still reports the finished restore.
def swap_then_disconnect(*args):
    real_swap(*args)
    patcher.start()
patcher = patch.object(recovery, "_maintenance", side_effect=psycopg.OperationalError("synthetic"))
with patch.object(recovery, "_swap", swap_then_disconnect):
    result = restore(path, 150)
patcher.stop()
assert result.safety_backup.exists() and derived() == [result.previous_database]

# Undo has the same guards and never drops the previous database.
previous = result.previous_database
for name in ("postgres", LIVE, previous + "x", previous.replace("_before_", "_candidate_"),
             "other" + previous, previous[:-14] + "9" * 13 + "x", ""):
    rejected(lambda: undo_restore(name, confirm=LIVE, clock=at()), "not a database kept", kept=[previous])
missing = previous[:-14] + "20000101000000"
rejected(lambda: undo_restore(missing, confirm=LIVE, clock=at()), "does not exist", kept=[previous])
rejected(lambda: undo_restore(previous, confirm="x", clock=at()), "exact name", kept=[previous])
for name in (LIVE, previous):
    other = connect(name)
    rejected(lambda: undo_restore(previous, confirm=LIVE, clock=at()), "still connected", kept=[previous])
    other.close()
with patch.object(recovery, "_swap", broken_swap):
    rejected(lambda: undo_restore(previous, confirm=LIVE, clock=at()), "PostgreSQL", kept=[previous])
assert any("Sonradan" in row for row in content(previous)["django_app_account"])
''')


LATE = r'''
seed()
path = backup()
real_read, real_swap = recovery._read, recovery._swap
def after_read(name, action):
    """Run action once, right after the first finished read of this database."""
    done = []
    def read(database):
        result = real_read(database)
        if not done and database == name:
            done.append(True)
            action()
        return result
    return patch.object(recovery, "_read", read)
def ends_with(error):
    """The swap really commits, then the call fails."""
    def swap(*args):
        real_swap(*args)
        raise error
    return patch.object(recovery, "_swap", swap)
'''


def test_writes_just_before_the_swap_are_never_lost(recover):
    recover(LATE + r'''
# Committed after the last read before the swap: only the kept database has it, so swap back.
with after_read(LIVE, lambda: add_row("late1")):
    rejects(lambda: restore(path, 100), RecoveryError, "Live data changed")
assert has_row("late1") and derived() == []

# The same when the commit of the swap is followed by an error.
with after_read(LIVE, lambda: add_row("late2")):
    calls = []
    def swap(*args):
        real_swap(*args)
        calls.append(args)
        if len(calls) == 1:
            raise psycopg.OperationalError("synthetic")
    with patch.object(recovery, "_swap", swap):
        rejects(lambda: restore(path, 110), RecoveryError, "Live data changed")
assert has_row("late2") and derived() == [] and len(calls) == 2

# A client already uses the restored database: swapping back is refused, and both names are reported.
held = []
real_previous = LIVE + "_before_" + (T1 + timedelta(seconds=120)).strftime("%Y%m%d%H%M%S")
def hold(database):
    if database == real_previous and not held:
        held.append(connect(LIVE))
    result = real_read(database)
    if database == LIVE and not has_row("late3"):
        add_row("late3")
    return result
with patch.object(recovery, "_read", hold):
    error = str(rejects(lambda: restore(path, 120), RecoveryError, "swapping back failed"))
held[0].close()
assert f"{real_previous} holds the late writes" in error and f"{LIVE} holds the restored backup" in error
assert str(SAFE) in error and derived() == [real_previous]
assert has_row("late3", real_previous) and not has_row("late3")
undo_restore(real_previous, confirm=LIVE, clock=at(0, 125))
assert has_row("late3")
(undone,) = derived()

# A write into the restored database before it is swapped back is kept too.
def hold(database):
    result = real_read(database)
    if database == LIVE and not has_row("late4"):
        add_row("late4")
    elif "_before_" in database:
        add_row("into-restored")
    return result
with patch.object(recovery, "_read", hold):
    error = str(rejects(lambda: restore(path, 130), RecoveryError, "Live data changed"))
(candidate,) = set(derived()) - {undone}
assert candidate in error and has_row("into-restored", candidate)
assert has_row("late4") and not has_row("into-restored")
''')


@pytest.mark.parametrize("raised", ["psycopg.OperationalError('private detail')", "KeyboardInterrupt()"])
def test_an_error_after_the_swap_commit_still_reports_the_truth(recover, raised):
    recover(LATE + f"raised = {raised}\n" + r'''
add_row("before-restore")
with ends_with(raised):
    result = restore(path, 100)
previous = result.previous_database
assert derived() == [previous] and result.safety_backup.exists()
assert not has_row("before-restore") and has_row("before-restore", previous)

with ends_with(raised):
    undone = undo_restore(previous, confirm=LIVE, clock=at(0, 110))
assert derived() == [undone] and has_row("before-restore") and not has_row("before-restore", undone)

# Neither the call nor the lookup answers: both possible names are reported, for restore and undo.
def unreachable(error):
    def swap(*args):
        real_swap(*args)
        blocked.start()
        raise error
    return patch.object(recovery, "_swap", swap)
blocked = patch.object(recovery, "_maintenance", side_effect=psycopg.OperationalError("private detail"))
with unreachable(raised):
    error = str(rejects(lambda: restore(path, 120), RecoveryError, "outcome of the swap is unknown"))
blocked.stop()
(previous,) = set(derived()) - {undone}
assert previous in error and LIVE in error and str(SAFE) in error and "private" not in error
with unreachable(raised):
    error = str(rejects(lambda: undo_restore(previous, confirm=LIVE, clock=at(0, 130)), RecoveryError,
                        "outcome of the swap is unknown"))
blocked.stop()
(again,) = set(derived()) - {undone}
assert previous in error and again in error and "private" not in error and has_row("before-restore")

# The backup is live, but the comparison for late writes was cut off: say so and give the names.
def cut(database):
    if "_before_" in database:
        raise raised
    return real_read(database)
with patch.object(recovery, "_read", cut):
    error = str(rejects(lambda: restore(path, 140), RecoveryError, "could not be checked for late writes"))
(previous,) = set(derived()) - {undone, again}
assert previous in error and str(SAFE) in error and "private" not in error
''')


def test_an_existing_database_name_is_never_taken_for_a_finished_swap(recover):
    recover(LATE + r'''
def oid(name):
    with connect() as c:
        return c.execute("select oid from pg_database where datname = %s", [name]).fetchone()[0]
add_row("before-restore")
# The name for the previous database is taken.
taken = LIVE + "_before_" + (T1 + timedelta(seconds=100)).strftime("%Y%m%d%H%M%S")
with connect() as c:
    c.execute(f'create database "{taken}"')
ids = oid(LIVE), oid(taken)
rejected(lambda: restore(path, 100), "PostgreSQL", kept=[taken])
assert (oid(LIVE), oid(taken)) == ids and has_row("before-restore") and content(taken) == {}

# Undoing an undo within the same second needs a name that still exists.
previous = restore(path, 110).previous_database
undone = undo_restore(previous, confirm=LIVE, clock=at(0, 120))
ids = oid(LIVE), oid(undone)
rejected(lambda: undo_restore(undone, confirm=LIVE, clock=at(0, 120)), "PostgreSQL", kept=[taken, undone])
assert (oid(LIVE), oid(undone)) == ids and has_row("before-restore")
again = undo_restore(undone, confirm=LIVE, clock=at(0, 121))
assert oid(LIVE) == ids[1] and oid(again) == ids[0] and not has_row("before-restore")

# Unknown outcome of a swap that did not happen: the candidate stays, because its name is the evidence.
blocked = patch.object(recovery, "_exists", side_effect=psycopg.OperationalError("private detail"))
def lost(*args):
    blocked.start()
    raise psycopg.OperationalError("private detail")
before = content()
with patch.object(recovery, "_swap", lost):
    error = str(rejects(lambda: restore(path, 130), RecoveryError, "outcome of the swap is unknown"))
blocked.stop()
(candidate,) = set(derived()) - {taken, again}
assert "_candidate_" in candidate and f"If {candidate} still exists, {LIVE} is unchanged" in error
assert content() == before and "private" not in error
with patch.object(recovery, "_swap", lost):
    error = str(rejects(lambda: undo_restore(again, confirm=LIVE, clock=at(0, 140)), RecoveryError,
                        "outcome of the swap is unknown"))
blocked.stop()
assert f"If {again} still exists, {LIVE} is unchanged" in error and content() == before

# An overlapping run consumes the kept database first: this run did not swap anything.
real_swap = recovery._swap
def overtaken(live, incoming, outgoing):
    real_swap(live, incoming, taken + "_other")
    real_swap(live, incoming, outgoing)
with patch.object(recovery, "_swap", overtaken):
    rejects(lambda: undo_restore(again, confirm=LIVE, clock=at(0, 150)), RecoveryError, "PostgreSQL")
''')


def test_recurring_occurrences_post_once_across_a_restore(recover):
    recover(r'''
owners = seed()  # the 21 December occurrence is already posted
path = backup()
next_week = at(7)
resolve_due_occurrences(owners[0], clock=next_week)
connections.close_all()
restore(path)
def due(): return sorted(str(o.due_date) for o in RecurringOccurrence.objects.filter(owner=owners[0]))
assert due() == ["2026-12-21"]
balance = totals(owners, at())[0]
assert resolve_due_occurrences(owners[0], clock=at()) == []
assert len(resolve_due_occurrences(owners[0], clock=next_week)) == 1
assert resolve_due_occurrences(owners[0], clock=next_week) == []
assert due() == ["2026-12-21", "2026-12-28"]
assert sorted(m - n for (_, m), (_, n) in zip(totals(owners, next_week)[0], balance) if n is not None) == [0, 2500], balance
''')


def test_rehearsal_brings_back_what_each_user_sees_and_no_old_access(recover):
    recover(r'''
import zipfile
from django.test import Client
from finance_tracker.django_app.exports import EXPORTS, export_archive
from finance_tracker.django_app.financial_profile import profile_summary
from finance_tracker.django_app.goals import close_goal, goal_list
from finance_tracker.django_app.services import snapshot_history
owners = seed()
def files(owner):
    with zipfile.ZipFile(io.BytesIO(export_archive(owner, clock=at()))) as bundle:
        return {name: bundle.read(name) for name in bundle.namelist()}
def seen():
    """Every exported record of both owners, and the figures their pages calculate from them."""
    result = [(files(o), goal_list(o, overview=recorded_accounts(o, clock=at())), profile_summary(o, today=T1.date()),
               snapshot_history(o), [report_detail(o, pk) for pk in MonthlyReport.objects.filter(owner=o).values_list("pk", flat=True)]) for o in owners]
    connections.close_all()
    return result
def signed_in(who):
    c = Client(HTTP_HOST="127.0.0.1"); c.force_login(who); return c
def may_sign_in(email):
    result = Client(HTTP_HOST="127.0.0.1").login(username=email, password=LOGIN)
    connections.close_all()
    return result
old = signed_in(owners[0])
assert old.get("/profil/").status_code == 200
saved = seen()
assert all(len(text.splitlines()) > 1 for exported, *_ in saved for text in exported.values()) and len(saved[0][0]) == len(EXPORTS)
assert saved[0][0] != saved[1][0] and not may_sign_in("suspended@example.invalid")
path = backup()

# Everything the backup holds changes afterwards.
for owner in owners:
    save_profile(owner, expected_version=1, income="1.00", expenses="2.00", clock=at())
    goal = goal_list(owner, overview=recorded_accounts(owner, clock=at()))["active"][0]
    close_goal(owner, goal_id=goal["id"], expected_version=2, clock=at())
    cash = Account.objects.get(owner=owner, unit="USD")
    record_money_flow(owner, account_id=cash.pk, expected_version=cash.version, direction="add", amount="9.00", submission_key=uuid4(), clock=at())
    capture_snapshots(owner, clock=at())
    generate_report(owner, period_start=date(2026, 11, 1), expected_latest_id=MonthlyReport.objects.get(owner=owner).pk, clock=at())
User.objects.filter(email="suspended@example.invalid").update(is_active=True)
AdminCredential.objects.all().delete()
connections.close_all()
assert may_sign_in("suspended@example.invalid")
changed = seen()
assert all(a[part] != b[part] for a, b in zip(changed, saved) for part in range(5))

restore(path)
def before_the_pause(result):
    """The restore writes one cell of the export: the time from which the schedule is paused."""
    for exported, *_ in result:
        text = exported["rapor_zamanlama.csv"]
        assert text.count(b"2026-12-21T12:01:40+00:00") == 1
        exported["rapor_zamanlama.csv"] = text.replace(b"2026-12-21T12:01:40+00:00", b"")
    return result
assert before_the_pause(seen()) == saved
assert not may_sign_in("suspended@example.invalid")
key = AdminCredential.objects.get()
assert (key.credential_id, key.user.email, bytes(key.public_key)) == ("synthetic-key", "admin@example.invalid", b"x")
# The old session is dead, a new one works, and an Admin still sees no financial page.
assert old.get("/profil/").url.startswith("/login/")
assert signed_in(owners[0]).get("/profil/disa-aktar/").status_code == 200
assert signed_in(key.user).get("/profil/disa-aktar/").status_code == 403
# Rules on the newer tables came back too, and the next versions continue from the restored rows.
raw_fails("goal_link_one_active_per_account", "INSERT INTO django_app_goalaccountlink (owner_id, goal_id, account_id, created_at)"
          " SELECT owner_id, goal_id, account_id, created_at FROM django_app_goalaccountlink LIMIT 1")
raw_fails("profile_income_range", "UPDATE django_app_financialprofile SET income_minor = -1")
raw_fails("append-only", "DELETE FROM django_app_movementconfirmation")
raw_fails("append-only", "UPDATE django_app_monthlyreport SET payload = '{}'")
assert save_profile(owners[0], expected_version=1, income="3.00", expenses="", clock=at()).version == 2
''')


def test_schedules_stay_paused_after_a_restore_and_its_undo(recover):
    recover(r'''
owners = seed()
path = backup()
january, february = (lambda day=day: day for day in (datetime(2027, 1, 21, 6, 0, tzinfo=timezone.utc), datetime(2027, 2, 21, 6, 0, tzinfo=timezone.utc)))
def run(clock):
    result = run_due_reports(clock=clock)["done"]
    connections.close_all()
    return result
def periods(): return sorted(MonthlyReport.objects.values_list("owner_id", "period_start"))
# One schedule was paused by an earlier restore already: its time stays.
ReportSchedule.objects.filter(owner=owners[1]).update(paused_at=T0)
connections.close_all()
result = restore(path)
restored = periods()
assert run(january) == 0 and periods() == restored
undo_restore(result.previous_database, confirm=LIVE, clock=at(0, 200))
assert [row[-1] for row in schedules()] == [at(0, 200)(), T0] and run(january) == 0
assert resume_schedules(clock=january) == 2 and [row[-1] for row in schedules()] == [None, None]
assert run(january) == 0 and run(february) == 2  # due at the resumption itself is not made up for
assert periods() == sorted(restored + [(o.pk, date(2027, 1, 1)) for o in owners])
connections.close_all()

# A kept database from before the schedules existed can still be put back.
(undone,) = derived()
with connect(undone) as c:
    c.execute("drop table django_app_joboccurrence"); c.execute("drop table django_app_reportschedule")
undo_restore(undone, confirm=LIVE, clock=at(0, 300))
assert "django_app_reportschedule" not in content()
''')


def test_an_old_reminder_does_not_return_with_a_backup(recover):
    recover(r'''
from django.core import mail
from django.test import override_settings
from finance_tracker.django_app.schedule import run_due_reminders
owners = seed()
User.objects.filter(pk__in=[o.pk for o in owners]).update(email_verified=True)
def january(day, hour=6): return lambda: datetime(2027, 1, day, hour, 0, tzinfo=timezone.utc)
def remind(clock, backend="locmem"):
    with override_settings(EMAIL_BACKEND=f"django.core.mail.backends.{backend}.EmailBackend", REMINDER_EMAIL_FROM="x@sender.invalid", WEBAUTHN_ORIGIN="https://finance.invalid"):
        counts = run_due_reminders(clock=clock)
    connections.close_all()
    return {name: number for name, number in counts.items() if number}
def rows():
    found = list(JobOccurrence.objects.filter(kind="reminder").order_by("pk").values_list("owner_id", "period_start", "status", "attempts"))
    connections.close_all()
    return found
DEC = date(2026, 12, 1)
mail.outbox = []
# The first owner's reminder of 18 January is not in the backup at all; the second owner's first attempt had failed.
ReportSchedule.objects.filter(owner=owners[0]).update(enabled=False)
with patch("django.core.mail.backends.locmem.EmailBackend.open", side_effect=TimeoutError):
    assert remind(january(18)) == {"failed": 1}
ReportSchedule.objects.update(enabled=True)
connections.close_all()
path = backup()
assert remind(january(18, 7)) == {"sent": 2} and len(mail.outbox) == 2
restore(path)
assert rows() == [(owners[1].pk, DEC, "failed", 1)]
assert remind(january(18, 8)) == {}  # paused
assert resume_schedules(clock=january(18, 9)) == 2
assert remind(january(18, 10)) == remind(january(20)) == {} and len(mail.outbox) == 2 and rows() == [(owners[1].pk, DEC, "failed", 1)]
# The next one goes out as usual.
assert remind(lambda: datetime(2027, 2, 18, 6, 0, tzinfo=timezone.utc)) == {"sent": 2} and len(mail.outbox) == 4
''')


def test_price_round_is_not_repeated_or_doubled_across_a_restore(recover):
    recover(r'''
from django.test import override_settings
from finance_tracker.django_app.services import refresh_prices
owner, _ = seed()
calls = []
def fetch(base, quote, start, end):
    calls.append(end)
    return {end: Decimal("4000")}
def refresh(clock):
    result = refresh_prices(owner, clock=clock)
    connections.close_all()
    return result
def days(): return [str(p.effective_date) for p in PriceObservation.objects.filter(owner=owner, source="api").order_by("pk")]
next_day = at(1)
with override_settings(PRICE_PROVIDER="frankfurter"), patch("finance_tracker.django_app.price_provider.fetch_rates", fetch):
    assert refresh(at()) == "saved" and days() == ["2026-12-21"]
    path = backup()
    assert refresh(next_day) == "saved" and days() == ["2026-12-21", "2026-12-22"]
    connections.close_all()
    restore(path)
    assert days() == ["2026-12-21"]
    calls.clear()
    assert refresh(at()) == "recent" and calls == []  # the round inside the backup is remembered
    assert refresh(next_day) == "saved" and refresh(next_day) == "recent" and len(calls) == 1
    assert days() == ["2026-12-21", "2026-12-22"]
''')


def test_secrets_stay_out_of_output_errors_and_arguments(recover):
    recover(r'''
seed()
real_popen, seen = subprocess.Popen, []
class Recorder(real_popen):
    def __init__(self, args, **kw):
        env = kw.get("env")
        assert env is not None and not any(k.startswith("FINANCE_TRACKER_") for k in env)
        assert ("PGPASSWORD" in env) == args[0].startswith("pg_") and PASS not in env.values()
        seen.append(" ".join(map(str, args)))
        super().__init__(args, **kw)
os.environ["FINANCE_TRACKER_BACKUP_PASSPHRASE"] = PASS
out = io.StringIO()
def failing(*args):
    try:
        call_command(*args, stdout=out, stderr=out)
    except CommandError:
        seen.append(traceback.format_exc())
        return
    raise AssertionError("expected CommandError")
with patch("subprocess.Popen", Recorder):
    call_command("backup_database", str(OUT), stdout=out)
    path = next(p for p in OUT.iterdir() if p.suffix == ".gpg")
    call_command("restore_database", str(path), stdout=out)
    assert derived() == []
    call_command("restore_database", str(path), "--safety-directory", str(SAFE), "--confirm", LIVE, stdout=out)
    (previous,) = derived()
    assert previous in out.getvalue() and str(SAFE) in out.getvalue()
    assert "paused" in out.getvalue() and "run_scheduled_jobs --resume" in out.getvalue()
    call_command("restore_database", "--undo", previous, "--confirm", LIVE, stdout=out)
    assert "_undone_" in out.getvalue() and "sessions" in out.getvalue().split("_undone_")[-1]
    assert "run_scheduled_jobs --resume" in out.getvalue().split("_undone_")[-1]
    os.environ["FINANCE_TRACKER_BACKUP_PASSPHRASE"] = "another-" + PASS
    failing("restore_database", str(path))
    DB["PASSWORD"] = "wrong-" + DB["PASSWORD"]
    failing("backup_database", str(OUT))
text = "\n".join(seen) + out.getvalue()
assert any("pg_dump" in s for s in seen) and any("gpg" in s for s in seen) and any("CommandError" in s for s in seen)
real_password = DB["PASSWORD"].removeprefix("wrong-")
assert PASS not in text and real_password not in text
''')


def test_failed_backups_leave_no_file_or_database(recover):
    recover(r'''
seed()
loose = folder("loose"); loose.chmod(0o750)
plain = Path.cwd() / "plain"; plain.write_text("")
for bad in (loose, plain, Path.cwd() / "missing"):
    rejected(lambda: backup(directory=bad), "private directory")
rejected(lambda: restore(OUT / "x", safety_directory=loose), "private directory")

real_popen = subprocess.Popen
def failing_tool(tool):
    """The tool delivers its complete output, then reports a failure."""
    def popen(args, **kw):
        if args[0] == tool and "--version" not in args:
            args = ["sh", "-c", '"$@"; exit 3', "sh", *args]
        return real_popen(args, **kw)
    return patch("subprocess.Popen", popen)
for tool in ("pg_dump", "gpg", "pg_restore"):
    with failing_tool(tool):
        rejected(backup, "failed")
    assert list(OUT.iterdir()) == [], tool
with patch.dict(os.environ, PATH="/nonexistent"):
    rejected(backup, "tool")
def other_major(args, **kw): return real_popen(["echo", args[0] + " (PostgreSQL) 16.9"], **kw)
with patch("subprocess.Popen", other_major):
    rejected(backup, "major version")
real_rename = Path.rename
def second_rename_fails(self, target):
    if str(target).endswith(".gpg"):
        raise OSError("synthetic")
    return real_rename(self, target)
with patch.object(Path, "rename", second_rename_fails):
    rejected(backup, "file")
assert list(OUT.iterdir()) == []

path = backup()
before = {p.name: p.read_bytes() for p in OUT.iterdir()}
rejected(backup, "already exists")
assert {p.name: p.read_bytes() for p in OUT.iterdir()} == before
''')


def test_limited_operator_long_name_grants_and_settings_survive(make_db, derived_cleanup, run_pg):
    name = make_db()
    derived_cleanup(name)
    run_pg(name, RECOVERY + r'''
owner, reader, password = LIVE + "_owner", LIVE + "_reader", secrets.token_urlsafe(24)
long_name = LIVE + "x" * (63 - len(LIVE))
with connect() as c:
    c.execute(f"create role {owner} login createdb password '{password}'")
    c.execute(f"create role {reader}")
    c.execute(f"alter database {LIVE} owner to {owner}")
    c.execute(f"alter database {LIVE} rename to {long_name}")
    c.execute(f"revoke connect, temporary on database {long_name} from public")
    c.execute(f"grant connect on database {long_name} to {reader}")
    c.execute(f"alter database {long_name} set search_path = public, pg_catalog")
    c.execute(f"alter database {long_name} set default_transaction_read_only = off")
    c.execute(f"alter role {owner} in database {long_name} set statement_timeout = '5s'")
superuser = dict(DB)
def admin_connect():
    return psycopg.connect(host=DB["HOST"], port=DB["PORT"], user=superuser["USER"], password=superuser["PASSWORD"],
                           dbname="postgres", autocommit=True)
DB.update(NAME=long_name, USER=owner, PASSWORD=password)
LIVE = long_name
call_command("migrate", interactive=False, verbosity=0)
with connection.cursor() as c:
    c.execute(f"grant select on django_app_account to {reader}")
def properties():
    with connect() as c:
        return c.execute("""select pg_get_userbyid(datdba), encoding, datcollate, datctype, datlocprovider, datlocale,
            (select array_agg(a::text order by a::text) from unnest(datacl) a),
            (select array_agg(setrole::text || setconfig::text order by setrole) from pg_db_role_setting where setdatabase = d.oid)
            from pg_database d where datname = %s""", [LIVE]).fetchone()
def table_acl():
    with connect(LIVE) as c:
        return c.execute("select relacl::text, pg_get_userbyid(relowner) from pg_class where relname='django_app_account'").fetchone()
owners = seed()
before, acl = properties(), table_acl()
assert "search_path" in str(before) and "statement_timeout" in str(before) and reader in str(before[6]) and reader in acl[0]
path = backup()
result = restore(path)
assert (properties(), table_acl()) == (before, acl), (properties(), before)
assert len(result.previous_database) <= 63 and "_before_" in result.previous_database
undone = undo_restore(result.previous_database, confirm=LIVE, clock=at(0, 200))
assert len(undone) <= 63 and derived() == [undone]
# A setting this operator may not copy never blocks a backup; the restore refuses instead of losing it.
with admin_connect() as c:
    c.execute(f"alter role {reader} in database {LIVE} set statement_timeout = '5s'")
path = backup(300)
rejected(lambda: restore(path, 310), "PostgreSQL", kept=[undone])
rejected(lambda: restore_backup(path, passphrase=PASS, clock=at(0, 320)), "PostgreSQL", kept=[undone])
# Another long live name with the same beginning does not own this copy.
DB["NAME"] = LIVE[:-1] + "y"
rejects(lambda: undo_restore(undone, confirm=DB["NAME"], clock=at()), RecoveryError, "not a database kept")
''', timeout=300)


def test_restore_into_an_empty_database_on_a_new_server(recover, make_db, derived_cleanup):
    empty = make_db()
    derived_cleanup(empty)
    recover(f"empty = {empty!r}\n" + r'''
owners = seed()
saved, saved_totals, plans = content(), totals(owners), schedules()
path = backup()
DB["NAME"] = LIVE = empty
result = restore(path)
assert business(content()) == business(saved) and totals(owners) == saved_totals
assert all(not content()[name] and not saved[name] for name in ACCESS - {"django_app_reportschedule"})  # nothing to end here
assert schedules() == paused(plans, at(0, 100))
assert content(result.previous_database) == {} and derived() == [result.previous_database]
undone = undo_restore(result.previous_database, confirm=LIVE, clock=at(0, 200))  # the kept one has no tables
assert content() == {} and derived() == [undone]
''')
