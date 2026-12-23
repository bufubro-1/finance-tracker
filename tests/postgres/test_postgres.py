"""TASK-003: PostgreSQL constraints, triggers, replay, versions and races (scoped TC-002/040/043/058/067)."""

PRELUDE = r'''
import secrets, threading
from datetime import date, datetime, timezone
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import connection, connections, transaction, IntegrityError, DatabaseError
from finance_tracker.django_app.models import Account, BalanceObservation, UpdateBatch, UserSettings
from finance_tracker.django_app.services import (BalanceChange, CreationError, CurrencyLockedError, UpdateError,
    create_savings_account, record_balance_update, recorded_accounts, set_reporting_currency)
User = get_user_model()
def user(n): return User.objects.create_user(f"{n}-{uuid4().hex[:6]}@example.invalid", secrets.token_urlsafe(24))
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
TODAY = NOW.date()
clock = lambda: NOW
def account(owner, name="A", amount="10.00", unit="USD"):
    return create_savings_account(owner, name=name, unit=unit, opening_balance=amount, submission_key=uuid4(), clock=clock).account
def change(acc, amount="20.00", version=None, day=date(2026, 12, 9), reason=""):
    return BalanceChange(acc.pk, acc.version if version is None else version, amount, day, reason)
def rejects(fn, exc=Exception, text=None):
    try:
        fn()
    except exc as error:
        assert text is None or text in str(error), str(error)
        return error
    raise AssertionError("expected rejection")
def raw_fails(expect, sql, params=()):
    """The statement must fail, and the message must name the constraint or trigger text we expect."""
    with connection.cursor() as cursor:
        try:
            with transaction.atomic():
                cursor.execute(sql, params)
        except DatabaseError as error:
            assert expect in str(error), (expect, str(error))
            return
    raise AssertionError("database accepted: " + sql)
def wait_blocked(timeout=15):
    """Poll until some backend of this database waits on a lock (no sleeping on luck)."""
    import time
    deadline = time.time() + timeout
    while time.time() < deadline:
        with connections["default"].cursor() as c:
            c.execute("select count(*) from pg_stat_activity where datname=current_database() and wait_event_type='Lock'")
            if c.fetchone()[0]:
                return
        time.sleep(0.05)
    raise AssertionError("no backend became lock-blocked")
def in_thread(fn):
    box = {}
    def run():
        try:
            box["value"] = fn()
        except Exception as error:  # noqa: BLE001
            box["value"] = error
        finally:
            connections.close_all()
    thread = threading.Thread(target=run); thread.start()
    return thread, box
INSERT = ("INSERT INTO django_app_balanceobservation (owner_id, account_id, batch_id, cash_minor, effective_date, recorded_at, supersedes_id, reason) "
          "VALUES (%s,%s,%s,%s,%s,now(),%s,%s)")
'''


def test_migrate_from_zero_has_database_level_integrity(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
with connection.cursor() as c:
    c.execute("select conname from pg_constraint where conrelid='django_app_balanceobservation'::regclass and contype='f'")
    names = {r[0] for r in c.fetchall()}
    assert {"observation_account_same_owner", "observation_batch_same_owner", "observation_supersedes_same_chain"} <= names
a, b = user("a"), user("b")
acc_a, acc_b = account(a), account(b, "B")
batch_a = UpdateBatch.objects.get(owner=a)
batch_b = UpdateBatch.objects.get(owner=b)
root = BalanceObservation.objects.get(account=acc_a)
acc_a2 = account(a, "A2")  # a second account of the SAME owner isolates the chain FK
# raw inserts bypass services: cross-owner account / batch, and duplicate root for the date
raw_fails("observation_account_same_owner", INSERT, (b.pk, acc_a.pk, batch_b.pk, 1, "2026-01-01", None, ""))
raw_fails("observation_batch_same_owner", INSERT, (a.pk, acc_a.pk, batch_b.pk, 1, "2026-01-01", None, ""))
raw_fails("observation_one_root_per_date", INSERT, (a.pk, acc_a.pk, batch_a.pk, 1, root.effective_date, None, ""))
# revisions: other date, other account (same owner), other owner, missing reason
raw_fails("observation_supersedes_same_chain", INSERT, (a.pk, acc_a.pk, batch_a.pk, 1, "2026-01-02", root.pk, "x"))
raw_fails("observation_supersedes_same_chain", INSERT, (a.pk, acc_a2.pk, batch_a.pk, 1, root.effective_date, root.pk, "x"))
raw_fails("observation_supersedes_same_chain", INSERT, (b.pk, acc_b.pk, batch_b.pk, 1, root.effective_date, root.pk, "x"))
raw_fails("observation_correction_reason", INSERT, (a.pk, acc_a.pk, batch_a.pk, 1, root.effective_date, root.pk, ""))
raw_fails("prototype_cash_minor_range", INSERT, (a.pk, acc_a.pk, batch_a.pk, -1, "2026-01-03", None, ""))
with connection.cursor() as c:
    c.execute(INSERT, (a.pk, acc_a.pk, batch_a.pk, 2, root.effective_date, root.pk, "fix"))  # valid correction
raw_fails("supersedes_id", INSERT, (a.pk, acc_a.pk, batch_a.pk, 3, root.effective_date, root.pk, "second successor"))
# revision loops: self-reference, and pointing at a newer row
LOOP = ("INSERT INTO django_app_balanceobservation (id, owner_id, account_id, batch_id, cash_minor, effective_date, recorded_at, supersedes_id, reason) "
        "VALUES (%s,%s,%s,%s,1,%s,now(),%s,%s)")
raw_fails("observation_supersedes_older", LOOP, (900000, a.pk, acc_a.pk, batch_a.pk, "2026-02-01", 900000, "loop"))
with connection.cursor() as c:
    c.execute(LOOP, (900100, a.pk, acc_a.pk, batch_a.pk, "2026-02-02", None, ""))
raw_fails("observation_supersedes_older", LOOP, (900050, a.pk, acc_a.pk, batch_a.pk, "2026-02-02", 900100, "loop"))
# append-only: see also test_append_only_blocks_delete_and_truncate
raw_fails("append-only", "UPDATE django_app_balanceobservation SET cash_minor = 5")
raw_fails("append-only", "UPDATE django_app_updatebatch SET fingerprint = repeat('0',64)")
raw_fails("account_version_positive", "UPDATE django_app_account SET version = 0")
raw_fails("usersettings_known_currency_scale", "INSERT INTO django_app_usersettings (owner_id, reporting_currency, minor_unit_scale) VALUES (%s,'EUR',3)", (user("c").pk,))
''')


def test_migrate_from_0001_with_rows(make_db, run_pg):
    db = make_db()
    run_pg(db, PRELUDE.split("User = get_user_model()")[0] + r'''
from django.core.management import call_command
call_command("migrate", "identity", interactive=False, verbosity=0)
call_command("migrate", "django_app", "0001", interactive=False, verbosity=0)
import secrets
from uuid import uuid4
from django.contrib.auth import get_user_model
owner = get_user_model().objects.create_user("old@example.invalid", secrets.token_urlsafe(24))
keys = {}
other = get_user_model().objects.create_user("old2@example.invalid", secrets.token_urlsafe(24))
with connection.cursor() as c:
    for who in (owner, other):
        c.execute("insert into django_app_usersettings (owner_id, reporting_currency, minor_unit_scale) values (%s,'USD',2)", [who.pk])
    for n in range(5):  # several rows so FK checks are pending when the migration rewrites them
        who, key = (owner, other)[n % 2], uuid4()
        c.execute("insert into django_app_account (owner_id,name,normalized_name,kind,creation_key,creation_fingerprint,created_at) "
                  "values (%s,%s,%s,'savings',%s,repeat('a',64),now()) returning id", [who.pk, f"Old{n}", f"old{n}", key])
        acc = c.fetchone()[0]
        keys[acc] = (who.pk, key)
        c.execute("insert into django_app_balanceobservation (account_id,cash_minor,effective_date,recorded_at) values (%s,%s,'2026-11-01',now())", [acc, 12345 + n])
call_command("migrate", interactive=False, verbosity=0)
from finance_tracker.django_app.models import BalanceObservation, UpdateBatch, Account
assert BalanceObservation.objects.count() == 5 == Account.objects.count()
for o in BalanceObservation.objects.select_related("batch"):
    owner_id, key = keys[o.account_id]
    assert (o.owner_id, o.supersedes_id, o.reason, o.batch.submission_key) == (owner_id, None, "", key) and o.batch.fingerprint == "a" * 64
assert {a.version for a in Account.objects.all()} == {1}
assert {a.unit for a in Account.objects.all()} == {"USD"}
''')


def test_currency_lock_service_and_trigger(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
o = user("fx")
assert set_reporting_currency(o, "TRY").reporting_currency == "TRY"
assert set_reporting_currency(o, "EUR").reporting_currency == "EUR"  # no account yet
rejects(lambda: set_reporting_currency(o, "JPY"), ValueError)
p = user("lock")
account(p)
rejects(lambda: set_reporting_currency(p, "EUR"), CurrencyLockedError)
raw_fails("reporting currency is fixed", "UPDATE django_app_usersettings SET reporting_currency='EUR', minor_unit_scale=2 WHERE owner_id=%s", (p.pk,))
assert UserSettings.objects.get(owner=p).reporting_currency == "USD"
''')


def test_update_replay_versions_ownership_and_boundary(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
a, b = user("a"), user("b")
acc, other = account(a), account(b, "Other")
key = uuid4()
r = record_balance_update(a, changes=[change(acc, "92233720368547758.07")], submission_key=key, clock=clock)
assert r.created and r.observations[0].cash_minor == 2**63 - 1
acc.refresh_from_db(); assert acc.version == 2
again = record_balance_update(a, changes=[change(acc, "92233720368547758.07", version=1, reason="")], submission_key=key, clock=clock)
assert not again.created and again.batch.pk == r.batch.pk and acc.version == 2  # replay precedes version check
rejects(lambda: record_balance_update(a, changes=[change(acc, "1.00", version=1)], submission_key=key, clock=clock), UpdateError, "farklı bilgilerle")
rejects(lambda: record_balance_update(a, changes=[change(acc, "1.00", version=1)], submission_key=uuid4(), clock=clock), UpdateError, "değişti")
err = rejects(lambda: record_balance_update(a, changes=[change(acc, "1.00")], submission_key=uuid4(), clock=clock), UpdateError, "düzeltme nedeni")
assert err.code == "reason_required"
fixed = record_balance_update(a, changes=[change(acc, "1.00", reason="typo")], submission_key=uuid4(), clock=clock)
assert fixed.observations[0].supersedes.cash_minor == 2**63 - 1
# equal-valued deliberate update on a new date is not deduplicated
acc.refresh_from_db()
record_balance_update(a, changes=[change(acc, "1.00", day=date(2026, 12, 8))], submission_key=uuid4(), clock=clock)
assert BalanceObservation.objects.filter(account=acc).count() == 4
# foreign and missing ids look the same; future date; nothing created for them
e1 = rejects(lambda: record_balance_update(a, changes=[change(other, "1.00")], submission_key=uuid4(), clock=clock), UpdateError)
e2 = rejects(lambda: record_balance_update(a, changes=[BalanceChange(10**9, 1, "1.00", TODAY)], submission_key=uuid4(), clock=clock), UpdateError)
assert str(e1) == str(e2) and e1.code == e2.code == "not_found"
rejects(lambda: record_balance_update(a, changes=[change(acc, "1.00", day=date(2026, 12, 11), version=acc.version)], submission_key=uuid4(), clock=clock), UpdateError, "gelecekte")
other.refresh_from_db(); assert other.version == 1 and BalanceObservation.objects.filter(account=other).count() == 1
# recorded view: latest eligible active revision
card = recorded_accounts(a, clock=clock)["accounts"][0]
assert card["minor"] == 1000 and str(card["effective_date"]) == "2026-12-10"  # opening dated today outranks older updates
assert Decimal(card["minor"]) / 100 == Decimal("10")
''')


def test_failure_after_partial_write_rolls_back_and_does_not_consume_key(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
a = user("a"); x, y = account(a, "X"), account(a, "Y")
key = uuid4()
real = BalanceObservation.objects.create
calls = []
def flaky(**kw):
    calls.append(1)
    if len(calls) == 2:
        raise RuntimeError("injected")
    return real(**kw)
before = BalanceObservation.objects.count()
with patch.object(BalanceObservation.objects, "create", side_effect=flaky):
    rejects(lambda: record_balance_update(a, changes=[change(x, "2"), change(y, "3")], submission_key=key, clock=clock), RuntimeError)
assert BalanceObservation.objects.count() == before and not UpdateBatch.objects.filter(submission_key=key).exists()
x.refresh_from_db(); y.refresh_from_db(); assert x.version == y.version == 1
assert record_balance_update(a, changes=[change(x, "2"), change(y, "3")], submission_key=key, clock=clock).created
''')


RACE = PRELUDE + r'''
def race(jobs):
    barrier, out = threading.Barrier(len(jobs)), [None] * len(jobs)
    def work(i):
        try:
            barrier.wait()
            out[i] = jobs[i]()
        except Exception as error:  # noqa: BLE001
            out[i] = error
        finally:
            connections.close_all()
    threads = [threading.Thread(target=work, args=(i,)) for i in range(len(jobs))]
    [t.start() for t in threads]; [t.join(60) for t in threads]
    return out
'''


def test_concurrent_same_key_same_payload_commits_once(migrated, run_pg):
    run_pg(migrated, RACE + r'''
a = user("a"); acc = account(a)
key = uuid4()
intent = [change(acc, "5.00")]
job = lambda: record_balance_update(a, changes=intent, submission_key=key, clock=clock)
out = race([job] * 6)
assert all(not isinstance(r, Exception) for r in out), out
assert sum(r.created for r in out) == 1 and len({r.batch.pk for r in out}) == 1
assert UpdateBatch.objects.filter(submission_key=key).count() == 1
acc.refresh_from_db(); assert acc.version == 2
connections.close_all()  # retry after reconnecting replays the stored result
assert not job().created
''')


def test_concurrent_same_key_changed_payload_and_stale_versions(migrated, run_pg):
    run_pg(migrated, RACE + r'''
a = user("a"); acc = account(a)
key = uuid4()
out = race([lambda: record_balance_update(a, changes=[change(acc, "5.00")], submission_key=key, clock=clock),
            lambda: record_balance_update(a, changes=[change(acc, "6.00")], submission_key=key, clock=clock)])
wins = [r for r in out if not isinstance(r, Exception)]
fails = [r for r in out if isinstance(r, UpdateError)]
assert len(wins) == len(fails) == 1 and fails[0].code == "key_conflict", out
# two different submissions from one version: exactly one wins, the other is stale
acc.refresh_from_db()
out = race([lambda i=i: record_balance_update(a, changes=[change(acc, f"{i}.00", day=date(2026, 12, 1 + i))], submission_key=uuid4(), clock=clock) for i in range(4)])
assert sum(not isinstance(r, Exception) for r in out) == 1 and all(r.code == "stale" for r in out if isinstance(r, Exception)), out
# opposite account order across two submissions does not deadlock
x, y = account(a, "X"), account(a, "Y")
out = race([lambda: record_balance_update(a, changes=[change(x, "1"), change(y, "1")], submission_key=uuid4(), clock=clock),
            lambda: record_balance_update(a, changes=[change(y, "2"), change(x, "2")], submission_key=uuid4(), clock=clock)])
assert sum(not isinstance(r, Exception) for r in out) == 1, out
''')


def test_append_only_blocks_delete_and_truncate(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
a = user("a"); acc = account(a)
record_balance_update(a, changes=[change(acc, "2.00", day=TODAY, reason="fix")], submission_key=uuid4(), clock=clock)
fix = BalanceObservation.objects.get(supersedes__isnull=False)
raw_fails("append-only", "DELETE FROM django_app_balanceobservation WHERE id=%s", (fix.pk,))
raw_fails("append-only", "DELETE FROM django_app_updatebatch WHERE id=%s", (fix.batch_id,))
raw_fails("django_app_balanceobservation rows are append-only", "TRUNCATE django_app_balanceobservation CASCADE")
raw_fails("django_app_updatebatch rows are append-only", "TRUNCATE django_app_updatebatch CASCADE")
rejects(lambda: BalanceObservation.objects.filter(pk=fix.pk).delete(), DatabaseError, "append-only")
assert recorded_accounts(a, clock=clock)["accounts"][0]["minor"] == 200 and UpdateBatch.objects.count() == 2
''')


def test_currency_lock_cannot_be_bypassed(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
a, b = user("a"), user("b")
account(a); set_reporting_currency(b, "EUR")
msg = "reporting currency is fixed"
raw_fails(msg, "DELETE FROM django_app_usersettings WHERE owner_id=%s", (a.pk,))
raw_fails(msg, "UPDATE django_app_usersettings SET owner_id=%s WHERE owner_id=%s", (b.pk, a.pk))  # away from an owner with accounts
raw_fails(msg, "UPDATE django_app_usersettings SET owner_id=%s WHERE owner_id=%s", (a.pk, b.pk))  # onto an owner with accounts
# INSERT for an owner with accounts: remove the row with the trigger off (superuser, disposable db), then try again
with connection.cursor() as c:
    c.execute("ALTER TABLE django_app_usersettings DISABLE TRIGGER usersettings_currency_lock")
    c.execute("DELETE FROM django_app_usersettings WHERE owner_id=%s", (a.pk,))
    c.execute("ALTER TABLE django_app_usersettings ENABLE TRIGGER usersettings_currency_lock")
raw_fails(msg, "INSERT INTO django_app_usersettings (owner_id, reporting_currency, minor_unit_scale) VALUES (%s,'EUR',2)", (a.pk,))
rejects(lambda: set_reporting_currency(a, "EUR"), CurrencyLockedError)  # the service refuses to re-create the row too
assert not UserSettings.objects.filter(owner=a).exists()
''')


def test_recorded_accounts_reads_latest_eligible_active_revision(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
from datetime import timedelta
a = user("a"); acc = account(a, amount="10.00")  # opening dated TODAY, recorded at NOW
# the correction is recorded EARLIER than the row it supersedes (clock moved back): only the successor filter picks it
record_balance_update(a, changes=[change(acc, "3.00", day=TODAY, reason="fix")], submission_key=uuid4(), clock=lambda: NOW - timedelta(hours=1))
assert recorded_accounts(a, clock=clock)["accounts"][0]["minor"] == 300
# a future-dated row (bypassing services) is not eligible yet
BalanceObservation.objects.create(owner=a, account=acc, batch=UpdateBatch.objects.filter(owner=a).first(), cash_minor=9999,
    effective_date=date(2026, 12, 11), recorded_at=NOW)
assert recorded_accounts(a, clock=clock)["accounts"][0]["minor"] == 300
assert recorded_accounts(a, clock=lambda: datetime(2026, 12, 11, 1, tzinfo=timezone.utc))["accounts"][0]["minor"] == 9999
''')


def test_account_creation_and_currency_change_serialize_on_settings_row(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
def pause(target, name, hold):
    """Wrap target.name so the first caller announces itself, then waits for `hold`."""
    real, entered = getattr(target, name), threading.Event()
    def wrapper(*a, **k):
        entered.set(); assert hold.wait(60)
        return real(*a, **k)
    return wrapper, entered
# A: a currency change holds the settings row; account creation must wait, then see EUR and write a USD holding (not cash).
o = user("a"); set_reporting_currency(o, "USD")
hold = threading.Event(); wrapper, entered = pause(UserSettings, "save", hold)
with patch.object(UserSettings, "save", wrapper):
    t1, r1 = in_thread(lambda: set_reporting_currency(o, "EUR"))
    assert entered.wait(30)
    t2, r2 = in_thread(lambda: create_savings_account(o, name="X", unit="USD", opening_balance="1", submission_key=uuid4(), clock=clock))
    wait_blocked(); assert t2.is_alive()
    hold.set(); t1.join(30); t2.join(30)
assert not isinstance(r1["value"], Exception) and not isinstance(r2["value"], Exception), (r1, r2)
assert UserSettings.objects.get(owner=o).reporting_currency == "EUR"
assert not BalanceObservation.objects.filter(owner=o).exists()
from finance_tracker.django_app.models import HoldingObservation
assert HoldingObservation.objects.filter(owner=o).count() == 1
# B: an account creation holds the settings row; a currency change must wait, then see the account and refuse.
o = user("b"); set_reporting_currency(o, "USD")
hold = threading.Event(); wrapper, entered = pause(Account.objects, "create", hold)
with patch.object(Account.objects, "create", wrapper):
    t1, r1 = in_thread(lambda: create_savings_account(o, name="Y", unit="USD", opening_balance="1", submission_key=uuid4(), clock=clock))
    assert entered.wait(30)
    t2, r2 = in_thread(lambda: set_reporting_currency(o, "EUR"))
    wait_blocked(); assert t2.is_alive()
    hold.set(); t1.join(30); t2.join(30)
assert not isinstance(r1["value"], Exception) and isinstance(r2["value"], CurrencyLockedError), (r1, r2)
assert UserSettings.objects.get(owner=o).reporting_currency == "USD"
''')


def test_opposite_lock_order_losers_are_stale_never_deadlocked(migrated, run_pg):
    run_pg(migrated, RACE + r'''
a = user("a")
for round_ in range(25):
    x, y = account(a, f"X{round_}"), account(a, f"Y{round_}")
    out = race([lambda: record_balance_update(a, changes=[change(x, "1"), change(y, "1")], submission_key=uuid4(), clock=clock),
                lambda: record_balance_update(a, changes=[change(y, "2"), change(x, "2")], submission_key=uuid4(), clock=clock)])
    losers = [r for r in out if isinstance(r, Exception)]
    assert len(losers) == 1 and isinstance(losers[0], UpdateError) and losers[0].code == "stale", out
''')


def test_same_key_other_account_loses_through_the_integrity_error_branch(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
a = user("a"); x, y = account(a, "X"), account(a, "Y")
key = uuid4()
record_balance_update(a, changes=[change(x, "5.00")], submission_key=key, clock=clock)
real, calls = UpdateBatch.objects.filter, []
def blind_first(*args, **kwargs):  # the loser's early lookup runs before the winner commits
    calls.append(kwargs)
    class Blind:
        def first(self): return None
    return Blind() if len(calls) == 1 else real(*args, **kwargs)
with patch.object(UpdateBatch.objects, "filter", side_effect=blind_first):
    err = rejects(lambda: record_balance_update(a, changes=[change(y, "6.00")], submission_key=key, clock=clock), UpdateError)
assert err.code == "key_conflict" and len(calls) == 2
y.refresh_from_db(); assert y.version == 1 and BalanceObservation.objects.filter(account=y).count() == 1
''')


def test_currency_change_waits_for_uncommitted_first_account_settings_row(migrated, run_pg):
    run_pg(migrated, RACE + r'''
o = user("first")  # no settings row yet: the first account creation inserts it
hold, entered = threading.Event(), threading.Event()
real = Account.objects.create
def paused(*a, **k):
    entered.set(); assert hold.wait(60)
    return real(*a, **k)
with patch.object(Account.objects, "create", paused):
    t1, r1 = in_thread(lambda: create_savings_account(o, name="First", unit="USD", opening_balance="1", submission_key=uuid4(), clock=clock))
    assert entered.wait(30)  # settings row inserted, uncommitted
    t2, r2 = in_thread(lambda: set_reporting_currency(o, "EUR"))
    wait_blocked(); assert t2.is_alive()
    hold.set(); t1.join(30); t2.join(30)
assert not isinstance(r1["value"], Exception) and isinstance(r2["value"], CurrencyLockedError), (r1, r2)
assert UserSettings.objects.get(owner=o).reporting_currency == "USD"
# concurrent first use of set_reporting_currency never leaks a raw IntegrityError
p = user("race")
out = race([lambda: set_reporting_currency(p, "EUR")] * 6)
assert all(not isinstance(r, Exception) for r in out), out
''')


HOLDINGS = PRELUDE + r'''
from finance_tracker.django_app.models import Asset, HoldingObservation
from finance_tracker.django_app.services import HoldingChange, get_or_create_asset, record_account_update
GRAM = {"kind": "gold", "unit": "gram"}
YESTERDAY = date(2026, 12, 9)
def hold(owner, acc, quantity, *, day=YESTERDAY, key=None, reason="", version=1, asset=GRAM):
    return record_account_update(owner, account_id=acc.pk, expected_version=version, effective_date=day,
        submission_key=key or uuid4(), reason=reason, holdings=[(asset, quantity)], clock=clock)
H_INSERT = ("INSERT INTO django_app_holdingobservation (owner_id, account_id, asset_id, batch_id, quantity, effective_date, "
            "recorded_at, supersedes_id, reason) VALUES (%s,%s,%s,%s,%s,%s,now(),%s,%s)")
'''


def test_holdings_same_owner_keys_and_append_only(migrated, run_pg):
    run_pg(migrated, HOLDINGS + r'''
a, b = user("a"), user("b")
acc_a = account(a, "A", "0", unit="gold")
acc_a2 = account(a, "A2", "0", unit="gold")
acc_b = account(b, "B", "0", unit="gold")
row = hold(a, acc_a, "1").holdings[0]
theirs = hold(b, acc_b, "1").holdings[0]
own = (a.pk, acc_a.pk, row.asset_id, row.batch_id)
day = str(YESTERDAY)
raw_fails("holding_account_same_owner", H_INSERT, (a.pk, acc_b.pk, row.asset_id, row.batch_id, 1, day, None, ""))
raw_fails("holding_asset_same_owner", H_INSERT, (a.pk, acc_a.pk, theirs.asset_id, row.batch_id, 1, "2026-01-01", None, ""))
raw_fails("holding_batch_same_owner", H_INSERT, (a.pk, acc_a.pk, row.asset_id, theirs.batch_id, 1, "2026-01-01", None, ""))
silver = get_or_create_asset(a, kind="currency", currency="EUR")
raw_fails("holding_supersedes_same_chain", H_INSERT, (a.pk, acc_a.pk, row.asset_id, row.batch_id, 1, "2026-01-02", row.pk, "x"))
raw_fails("holding_supersedes_same_chain", H_INSERT, (a.pk, acc_a2.pk, row.asset_id, row.batch_id, 1, day, row.pk, "x"))
raw_fails("holding observation asset must match account unit", H_INSERT, (a.pk, acc_a.pk, silver.pk, row.batch_id, 1, day, row.pk, "x"))
raw_fails("holding_one_root_per_date", H_INSERT, (*own, 1, day, None, ""))
raw_fails("holding_correction_reason", H_INSERT, (*own, 1, day, row.pk, ""))
raw_fails("holding_quantity_nonnegative", H_INSERT, (*own, -1, "2026-01-03", None, ""))
with connection.cursor() as c:
    c.execute(H_INSERT, (*own, 2, day, row.pk, "fix"))
raw_fails("supersedes_id", H_INSERT, (*own, 3, day, row.pk, "second successor"))
raw_fails("django_app_holdingobservation rows are append-only", "UPDATE django_app_holdingobservation SET quantity = 5")
raw_fails("django_app_holdingobservation rows are append-only", "DELETE FROM django_app_holdingobservation WHERE id=%s", (theirs.pk,))
raw_fails("django_app_holdingobservation rows are append-only", "TRUNCATE django_app_holdingobservation CASCADE")
raw_fails("django_app_holdingobservation rows are append-only", "TRUNCATE django_app_asset CASCADE")
raw_fails("violates foreign key constraint", "DELETE FROM django_app_asset WHERE id=%s", (row.asset_id,))
assert HoldingObservation.objects.count() == 6
''')


def test_referenced_asset_identity_is_locked(migrated, run_pg):
    run_pg(migrated, HOLDINGS + r'''
a = user("a"); acc = account(a, "G", "1", unit="gold")
used = HoldingObservation.objects.get(account=acc).asset_id
free = get_or_create_asset(a, kind="currency", currency="TRY")
msg = "a referenced asset keeps its kind"
for assignment in ("unit='ceyrek', karat=22", "karat=14, unit='yarim'", "kind='currency', unit='', currency='EUR'"):
    raw_fails(msg, f"UPDATE django_app_asset SET {assignment} WHERE id=%s", (used,))
with connection.cursor() as c:
    c.execute("UPDATE django_app_asset SET currency='EUR' WHERE id=%s", (free.pk,))  # unreferenced: allowed
assert Asset.objects.get(pk=used).unit == "gram"
eur_acc = Account.objects.create(owner=a, name="E", normalized_name="e", unit="EUR", created_at=NOW)
# an update racing an uncommitted first reference waits for it, then is refused
batch = UpdateBatch.objects.filter(owner=a).first()
def change_unit():
    with connection.cursor() as c:
        c.execute("UPDATE django_app_asset SET currency='TRY' WHERE id=%s", (free.pk,))
hold_open, inserted = threading.Event(), threading.Event()
def first_reference():
    with transaction.atomic():
        HoldingObservation.objects.create(owner=a, account=eur_acc, asset_id=free.pk, batch=batch, quantity=1,
            effective_date=date(2026, 1, 1), recorded_at=NOW)
        inserted.set(); assert hold_open.wait(60)
t1, r1 = in_thread(first_reference)  # this thread stays outside a transaction: pg_stat_activity is frozen inside one
assert inserted.wait(30)
t2, box = in_thread(change_unit)
wait_blocked(); assert t2.is_alive()
hold_open.set(); t1.join(30); t2.join(30)
assert not isinstance(r1.get("value"), Exception), r1
assert msg in str(box["value"]), box
assert Asset.objects.get(pk=free.pk).currency == "EUR"
''')


def test_holding_quantity_round_trips_exactly_as_numeric(migrated, run_pg):
    run_pg(migrated, HOLDINGS + r'''
a = user("a"); acc = account(a, "G", "0", unit="gold")
largest = "999999999999999999999999999999.99999999"
for version, value in enumerate((largest, "0.00000001", "12345678.12345678"), 1):
    row = hold(a, acc, value, day=date(2026, 12, version), version=version).holdings[0]
    assert HoldingObservation.objects.get(pk=row.pk).quantity == Decimal(value)
    with connection.cursor() as c:
        c.execute("SELECT quantity, pg_typeof(quantity)::text FROM django_app_holdingobservation WHERE id=%s", (row.pk,))
        assert c.fetchone() == (Decimal(value), "numeric")
''')


def test_holdings_concurrent_same_key_and_same_new_assets(migrated, run_pg):
    run_pg(migrated, RACE + HOLDINGS[len(PRELUDE):] + r'''
a = user("a"); acc = account(a, "G", "0", unit="gold")
key = uuid4()
job = lambda: record_account_update(a, account_id=acc.pk, expected_version=1, effective_date=YESTERDAY,
    submission_key=key, holdings=[(GRAM, "1")], clock=clock)
out = race([job] * 6)
assert all(not isinstance(r, Exception) for r in out), out
assert sum(r.created for r in out) == 1 and len({r.batch.pk for r in out}) == 1
assert Asset.objects.count() == 1 and HoldingObservation.objects.count() == 2
# two accounts concurrently creating the same owner asset neither deadlock nor duplicate
for round_ in range(10):
    b = user(f"b{round_}")
    set_reporting_currency(b, "USD")
    jobs = [lambda i=i: create_savings_account(b, name=f"G{i}", unit="gold", opening_balance=str(i),
                submission_key=uuid4(), clock=clock) for i in (1, 2)]
    out = race(jobs)
    assert all(not isinstance(r, Exception) for r in out), out
    assert Asset.objects.filter(owner=b).count() == 1
''')


def test_migration_0003_reverses_and_reapplies(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
from django.core.management import call_command
call_command("migrate", "django_app", "0002", interactive=False, verbosity=0)
with connection.cursor() as c:
    c.execute("select count(*) from pg_proc where proname in ('ft_asset_identity_lock', 'ft_append_only')")
    assert c.fetchone()[0] == 1  # 0002's function stays
call_command("migrate", interactive=False, verbosity=0)
raw_fails("account_known_kind", "INSERT INTO django_app_account (owner_id,name,normalized_name,kind,unit,version,created_at) "
          "VALUES (%s,'n','n','loan','USD',1,now())", (user("m").pk,))
''')


def test_concurrent_renames_to_same_name(migrated, run_pg):
    run_pg(migrated, RACE + r'''
from finance_tracker.django_app.services import rename_account
a = user("a")
x, y = account(a, "First"), account(a, "Second")
out = race([
    lambda: rename_account(a, account_id=x.pk, expected_version=1, name="Shared"),
    lambda: rename_account(a, account_id=y.pk, expected_version=1, name="SHARED"),
])
wins = [r for r in out if not isinstance(r, Exception)]
fails = [r for r in out if isinstance(r, UpdateError)]
assert len(wins) == len(fails) == 1 and fails[0].code == "duplicate", out
assert Account.objects.filter(owner=a, normalized_name="shared").count() == 1
''')


def test_archive_races_balance_update(migrated, run_pg):
    run_pg(migrated, RACE + r'''
from finance_tracker.django_app.services import set_account_archived
a = user("a")
acc = account(a)
yesterday = date(2026, 12, 9)
out = race([
    lambda: set_account_archived(a, account_id=acc.pk, expected_version=1, archived=True, clock=clock),
    lambda: record_balance_update(
        a, changes=[BalanceChange(acc.pk, 1, "20.00", yesterday)],
        submission_key=uuid4(), clock=clock,
    ),
])
wins = [r for r in out if not isinstance(r, Exception)]
fails = [r for r in out if isinstance(r, UpdateError)]
assert len(wins) == len(fails) == 1 and fails[0].code in ("stale", "archived"), out
acc.refresh_from_db()
assert acc.version == 2
if acc.archived_at is not None:
    assert BalanceObservation.objects.filter(account=acc).count() == 1
''')


def test_concurrent_same_date_adds_serialize_and_never_lose_an_update(migrated, run_pg):
    run_pg(migrated, RACE + HOLDINGS[len(PRELUDE):] + r'''
from datetime import timedelta
a = user("a")
acc = create_savings_account(a, name="TL", unit="TRY", opening_balance="0",
                             submission_key=uuid4(), clock=lambda: NOW - timedelta(days=1)).account
TRY = {"kind": "currency", "currency": "TRY"}
record_account_update(a, account_id=acc.pk, expected_version=1, effective_date=TODAY,
                      submission_key=uuid4(), holdings=[(TRY, "212", "set")], clock=clock)
# Two concurrent adds from version 2: one wins (base + winner), the loser gets "stale".
out = race([
    lambda: record_account_update(a, account_id=acc.pk, expected_version=2, effective_date=TODAY,
                                  submission_key=uuid4(), holdings=[(TRY, "100", "add")], clock=clock),
    lambda: record_account_update(a, account_id=acc.pk, expected_version=2, effective_date=TODAY,
                                  submission_key=uuid4(), holdings=[(TRY, "50", "add")], clock=clock),
])
wins = [r for r in out if not isinstance(r, Exception)]
fails = [r for r in out if isinstance(r, UpdateError)]
assert len(wins) == len(fails) == 1 and fails[0].code == "stale", out
acc.refresh_from_db()
assert acc.version == 3
first_total = wins[0].holdings[0].quantity
assert first_total in (Decimal("312"), Decimal("262"))
# Retrying the loser with the fresh version adds onto the winner's total: base + 100 + 50 = 362.
remaining = "50" if first_total == Decimal("312") else "100"
second = record_account_update(a, account_id=acc.pk, expected_version=3, effective_date=TODAY,
                               submission_key=uuid4(), holdings=[(TRY, remaining, "add")], clock=clock)
assert second.holdings[0].quantity == Decimal("362")
assert second.holdings[0].supersedes_id == wins[0].holdings[0].pk
assert recorded_accounts(a, clock=clock)["accounts"][0]["holdings"] == ["362 TRY"]
assert HoldingObservation.objects.filter(account=acc).count() == 4
''')


def test_savings_movements_same_owner_checks_and_append_only(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
from finance_tracker.django_app.models import SavingsMovement
with connection.cursor() as c:
    c.execute("select conname from pg_constraint where conrelid='django_app_savingsmovement'::regclass and contype='f'")
    names = {r[0] for r in c.fetchall()}
    assert {"movement_account_same_owner", "movement_counter_account_same_owner", "movement_batch_same_owner"} <= names
a, b = user("a"), user("b")
acc_a, acc_a2, acc_b = account(a, "A1"), account(a, "A2"), account(b, "B1")
batch_a = UpdateBatch.objects.filter(owner=a).first()
batch_b = UpdateBatch.objects.filter(owner=b).first()
M_INSERT = ("INSERT INTO django_app_savingsmovement "
            "(owner_id, account_id, batch_id, kind, amount, effective_date, counter_account_id, withdrawn_at, recorded_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,NULL,now())")
# Same-owner composite FKs
raw_fails("movement_account_same_owner", M_INSERT, (a.pk, acc_b.pk, batch_a.pk, "contribution", Decimal("1.00"), "2026-12-09", None))
raw_fails("movement_counter_account_same_owner", M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "internal_out", Decimal("1.00"), "2026-12-09", acc_b.pk))
raw_fails("movement_batch_same_owner", M_INSERT, (a.pk, acc_a.pk, batch_b.pk, "contribution", Decimal("1.00"), "2026-12-09", None))
# Amount, kind, internal<->counter and distinct-account checks
raw_fails("movement_amount_positive", M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "contribution", 0, "2026-12-09", None))
raw_fails("movement_amount_positive", M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "contribution", Decimal("0.00"), "2026-12-09", None))
raw_fails("movement_amount_positive", M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "contribution", -1, "2026-12-09", None))
raw_fails("overflow", M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "contribution", Decimal("1e30"), "2026-12-09", None))
raw_fails("movement_known_kind", M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "bonus", Decimal("1.00"), "2026-12-09", None))
raw_fails("movement_internal_counter_account", M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "internal_in", Decimal("1.00"), "2026-12-09", None))
raw_fails("movement_internal_counter_account", M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "contribution", Decimal("1.00"), "2026-12-09", acc_a2.pk))
raw_fails("movement_distinct_counter_account", M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "internal_out", Decimal("1.00"), "2026-12-09", acc_a.pk))
# Valid contribution and internal transfer succeed and round-trip as exact numeric
with connection.cursor() as c:
    c.execute(M_INSERT + " RETURNING id", (a.pk, acc_a.pk, batch_a.pk, "contribution", Decimal("5.25"), "2026-12-09", None))
    m_id = c.fetchone()[0]
    c.execute("SELECT amount, pg_typeof(amount)::text FROM django_app_savingsmovement WHERE id=%s", (m_id,))
    assert c.fetchone() == (Decimal("5.25000000"), "numeric")
    c.execute(M_INSERT, (a.pk, acc_a.pk, batch_a.pk, "internal_out", Decimal("2.00"), "2026-12-09", acc_a2.pk))
# Append-only except setting withdrawn_at once
raw_fails("append-only", "UPDATE django_app_savingsmovement SET amount = 999 WHERE id=%s", (m_id,))
with connection.cursor() as c:
    c.execute("UPDATE django_app_savingsmovement SET withdrawn_at = now() WHERE id=%s", (m_id,))
raw_fails("append-only", "UPDATE django_app_savingsmovement SET withdrawn_at = NULL WHERE id=%s", (m_id,))
raw_fails("append-only", "DELETE FROM django_app_savingsmovement WHERE id=%s", (m_id,))
raw_fails("append-only", "TRUNCATE django_app_savingsmovement CASCADE")
assert SavingsMovement.objects.count() == 2
''')


def test_single_unit_triggers_enforce_unit_immutability_and_matching_writes(migrated, run_pg):
    run_pg(migrated, HOLDINGS + r'''
from django.core.management import call_command
from finance_tracker.django_app.models import SavingsMovement
a = user("a")
usd = account(a, "USD", "100.00", unit="USD")
eur = account(a, "EUR", "50.00", unit="EUR")
gold = account(a, "Gold", "1.0", unit="gold")
gold2 = account(a, "Gold2", "2.0", unit="gold")
batch = UpdateBatch.objects.filter(owner=a).first()
eur_asset = Asset.objects.get(owner=a, kind="currency", currency="EUR")
gold_asset = Asset.objects.get(owner=a, kind="gold", unit="gram", karat=0)
legacy_coin = Asset.objects.create(owner=a, kind="gold", currency="", unit="ceyrek", karat=22)

# 1. Account.unit cannot change once created.
raw_fails("account unit cannot be changed", "UPDATE django_app_account SET unit='EUR' WHERE id=%s", (usd.pk,))
raw_fails("account unit cannot be changed", "UPDATE django_app_account SET unit='USD' WHERE id=%s", (gold.pk,))

# 2. BalanceObservation requires account.unit = usersettings.reporting_currency.
raw_fails("balance observation requires account unit to match reporting currency",
          INSERT, (a.pk, eur.pk, batch.pk, 100, "2026-12-09", None, ""))
raw_fails("balance observation requires account unit to match reporting currency",
          INSERT, (a.pk, gold.pk, batch.pk, 100, "2026-12-09", None, ""))

# 3. HoldingObservation requires non-reporting account AND matching single asset (never coins/karats).
raw_fails("holding observation is not allowed on a reporting-currency account",
          H_INSERT, (a.pk, usd.pk, gold_asset.pk, batch.pk, Decimal("1"), "2026-12-09", None, ""))
raw_fails("holding observation asset must match account unit",
          H_INSERT, (a.pk, gold.pk, eur_asset.pk, batch.pk, Decimal("1"), "2026-12-09", None, ""))
raw_fails("holding observation asset must match account unit",
          H_INSERT, (a.pk, eur.pk, gold_asset.pk, batch.pk, Decimal("1"), "2026-12-09", None, ""))
raw_fails("holding observation asset must match account unit",
          H_INSERT, (a.pk, gold.pk, legacy_coin.pk, batch.pk, Decimal("1"), "2026-12-09", None, ""))

# 4. SavingsMovement with a counter-account requires counter.unit = account.unit.
M_INSERT = ("INSERT INTO django_app_savingsmovement "
            "(owner_id, account_id, batch_id, kind, amount, effective_date, counter_account_id, withdrawn_at, recorded_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,NULL,now())")
raw_fails("transfer counter account must share the account unit",
          M_INSERT, (a.pk, usd.pk, batch.pk, "internal_out", Decimal("10.00"), "2026-12-09", eur.pk))
raw_fails("transfer counter account must share the account unit",
          M_INSERT, (a.pk, gold.pk, batch.pk, "internal_in", Decimal("0.5"), "2026-12-09", usd.pk))
with connection.cursor() as c:
    c.execute(M_INSERT, (a.pk, gold.pk, batch.pk, "internal_out", Decimal("0.5"), "2026-12-09", gold2.pk))
assert SavingsMovement.objects.count() == 1

# Migration 0006 reverses cleanly to 0005 and reapplies.
call_command("migrate", "django_app", "0005", interactive=False, verbosity=0)
call_command("migrate", interactive=False, verbosity=0)
raw_fails("account unit cannot be changed", "UPDATE django_app_account SET unit='TRY' WHERE id=%s", (usd.pk,))
''')


def test_concurrent_money_flow_and_undo_serialize_with_exact_version_and_replay(migrated, run_pg):
    run_pg(migrated, RACE + r'''
from datetime import timedelta
from django.core.management import call_command
from finance_tracker.django_app.models import SavingsMovement
from finance_tracker.django_app.services import (
    net_contributions, record_money_flow, undo_money_flow,
)
a = user("a")
acc = account(a, "Flow", "100.00", unit="USD")
assert UserSettings.objects.get(owner=a).timezone == "Europe/Istanbul"

# Two concurrent additions with the same expected version: exactly one wins, the other is stale.
out = race([
    lambda: record_money_flow(a, account_id=acc.pk, expected_version=1, direction="add",
                              amount="40.00", submission_key=uuid4(), clock=clock),
    lambda: record_money_flow(a, account_id=acc.pk, expected_version=1, direction="add",
                              amount="60.00", submission_key=uuid4(), clock=clock),
])
wins = [r for r in out if not isinstance(r, Exception)]
fails = [r for r in out if isinstance(r, UpdateError)]
assert len(wins) == len(fails) == 1 and fails[0].code == "stale", out
acc.refresh_from_db()
assert acc.version == 2
winner_amount = wins[0].movement.amount
loser_amount = "60.00" if winner_amount == Decimal("40.00") else "40.00"

# Retrying the loser with version 2 adds on top; both movements stay active on the same date.
second = record_money_flow(a, account_id=acc.pk, expected_version=2, direction="add",
                           amount=loser_amount, submission_key=uuid4(), clock=clock)
assert second.created and second.observation.cash_minor == 20000
assert SavingsMovement.objects.filter(account=acc, withdrawn_at__isnull=True).count() == 2
assert net_contributions(a, start=TODAY - timedelta(days=1), end=TODAY) == 10000

# Concurrent same-key same-payload replay commits once and returns the stored batch to every caller.
replay_key = uuid4()
job = lambda: record_money_flow(a, account_id=acc.pk, expected_version=3, direction="add",
                                amount="25.00", submission_key=replay_key, clock=clock)
out = race([job] * 6)
assert all(not isinstance(r, Exception) for r in out), out
assert sum(r.created for r in out) == 1 and len({r.batch.pk for r in out}) == 1
acc.refresh_from_db()
assert acc.version == 4 and recorded_accounts(a, clock=clock)["accounts"][0]["minor"] == 22500

# Concurrent same-key changed-payload: one wins, the other gets key_conflict.
conflict_key = uuid4()
out = race([
    lambda: record_money_flow(a, account_id=acc.pk, expected_version=4, direction="add",
                              amount="10.00", submission_key=conflict_key, clock=clock),
    lambda: record_money_flow(a, account_id=acc.pk, expected_version=4, direction="add",
                              amount="15.00", submission_key=conflict_key, clock=clock),
])
wins = [r for r in out if not isinstance(r, Exception)]
fails = [r for r in out if isinstance(r, UpdateError)]
assert len(wins) == len(fails) == 1 and fails[0].code == "key_conflict", out
acc.refresh_from_db()
assert acc.version == 5

# Concurrent undos of the same movement with distinct keys: exactly one succeeds.
target_mov = wins[0].movement
out = race([
    lambda: undo_money_flow(a, movement_id=target_mov.pk, expected_version=5,
                            submission_key=uuid4(), clock=clock),
    lambda: undo_money_flow(a, movement_id=target_mov.pk, expected_version=5,
                            submission_key=uuid4(), clock=clock),
])
wins = [r for r in out if not isinstance(r, Exception)]
fails = [r for r in out if isinstance(r, UpdateError)]
assert len(wins) == len(fails) == 1 and fails[0].code in ("invalid", "stale"), out
acc.refresh_from_db()
assert acc.version == 6 and recorded_accounts(a, clock=clock)["accounts"][0]["minor"] == 22500

# Migration 0007 reverses cleanly to 0006 and reapplies with default timezone.
call_command("migrate", "django_app", "0006", interactive=False, verbosity=0)
call_command("migrate", interactive=False, verbosity=0)
assert UserSettings.objects.get(owner=a).timezone == "Europe/Istanbul"
''')


def test_concurrent_recurring_resolution_posts_once(migrated, run_pg):
    run_pg(migrated, RACE + r'''
from datetime import timedelta
from finance_tracker.django_app.models import RecurringOccurrence, SavingsMovement
from finance_tracker.django_app.services import (
    create_recurring_flow, recorded_accounts, resolve_due_occurrences,
)
a = user("a")
t0 = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
t1 = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
acc = create_savings_account(
    a, name="Oto", unit="USD", opening_balance="100.00", submission_key=uuid4(), clock=lambda: t0,
).account
flow = create_recurring_flow(
    a, account_id=acc.pk, name="Haftalık", direction="add", amount="25.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=lambda: t0,
).flow

# Two threads resolving concurrently produce one occurrence, one posting batch and one balance change.
out = race([
    lambda: resolve_due_occurrences(a, clock=lambda: t1),
    lambda: resolve_due_occurrences(a, clock=lambda: t1),
])
assert all(not isinstance(r, Exception) for r in out), out
assert RecurringOccurrence.objects.filter(flow=flow).count() == 1
occ = RecurringOccurrence.objects.get(flow=flow)
assert occ.status == "posted" and occ.due_date == date(2026, 12, 21)
assert UpdateBatch.objects.filter(owner=a).count() == 2  # opening + one automatic posting
assert BalanceObservation.objects.filter(account=acc, origin="automatic").count() == 1
assert SavingsMovement.objects.filter(account=acc).count() == 1
acc.refresh_from_db()
assert acc.version == 2
assert recorded_accounts(a, clock=lambda: t1)["accounts"][0]["minor"] == 12500
''')


def test_resolve_due_occurrences_rechecks_archive_after_account_lock(migrated, run_pg):
    run_pg(migrated, PRELUDE + r'''
from finance_tracker.django_app.models import RecurringOccurrence, SavingsMovement
from finance_tracker.django_app.services import create_recurring_flow, resolve_due_occurrences

a = user("a")
t0 = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
t1 = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
acc = create_savings_account(
    a, name="ArşivKilit", unit="USD", opening_balance="100.00", submission_key=uuid4(), clock=lambda: t0,
).account
flow = create_recurring_flow(
    a, account_id=acc.pk, name="Haftalık", direction="add", amount="25.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=lambda: t0,
).flow

hold_open, locked = threading.Event(), threading.Event()
def archive_while_holding_lock():
    with transaction.atomic():
        row = Account.objects.select_for_update().get(pk=acc.pk)
        row.archived_at = t0
        row.version += 1
        row.save(update_fields=["archived_at", "version"])
        locked.set()
        assert hold_open.wait(60)

# Main thread stays outside a transaction so wait_blocked() sees live pg_stat_activity.
t_archive, r_archive = in_thread(archive_while_holding_lock)
t_resolve = None
try:
    assert locked.wait(30)
    t_resolve, r_resolve = in_thread(lambda: resolve_due_occurrences(a, clock=lambda: t1))
    wait_blocked()
    assert t_resolve.is_alive()
finally:
    hold_open.set()
    t_archive.join(30)
    if t_resolve is not None:
        t_resolve.join(30)

assert not isinstance(r_archive.get("value"), Exception), r_archive
assert r_resolve.get("value") == [], r_resolve
assert RecurringOccurrence.objects.filter(flow=flow).count() == 0
assert UpdateBatch.objects.filter(owner=a).count() == 1
assert BalanceObservation.objects.filter(account=acc, origin="automatic").count() == 0
assert SavingsMovement.objects.filter(account=acc).count() == 0
acc.refresh_from_db()
assert acc.archived_at == t0 and acc.version == 2
''')


def test_recurring_flows_postgres_integrity_and_migration_0008(migrated, run_pg):
    run_pg(migrated, HOLDINGS + r'''
from django.core.management import call_command
from finance_tracker.django_app.models import RecurringFlow, RecurringOccurrence, SavingsMovement
from finance_tracker.django_app.services import create_recurring_flow, record_money_flow

with connection.cursor() as c:
    c.execute("select conname from pg_constraint where conrelid='django_app_recurringflow'::regclass and contype='f'")
    flow_fks = {r[0] for r in c.fetchall()}
    assert "recurring_flow_account_same_owner" in flow_fks
    c.execute("select conname from pg_constraint where conrelid='django_app_recurringoccurrence'::regclass and contype='f'")
    occ_fks = {r[0] for r in c.fetchall()}
    assert {
        "recurring_occurrence_flow_same_owner",
        "recurring_occurrence_posting_batch_same_owner",
        "recurring_occurrence_undo_batch_same_owner",
    } <= occ_fks

a, b = user("a"), user("b")
t0 = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
acc_a = create_savings_account(a, name="A1", unit="USD", opening_balance="100.00", submission_key=uuid4(), clock=lambda: t0).account
acc_a2 = create_savings_account(a, name="A2", unit="USD", opening_balance="50.00", submission_key=uuid4(), clock=lambda: t0).account
acc_b = create_savings_account(b, name="B1", unit="USD", opening_balance="100.00", submission_key=uuid4(), clock=lambda: t0).account
gold_a = create_savings_account(a, name="G1", unit="gold", opening_balance="1.0", submission_key=uuid4(), clock=lambda: t0).account
gold_asset = Asset.objects.get(owner=a, kind="gold", unit="gram", karat=0)
batch_a_open = UpdateBatch.objects.filter(owner=a).order_by("pk").first()
batch_b = UpdateBatch.objects.filter(owner=b).first()

# Observation origin check constraints on both BalanceObservation and HoldingObservation.
raw_fails("observation_known_origin",
          "INSERT INTO django_app_balanceobservation "
          "(owner_id, account_id, batch_id, cash_minor, effective_date, recorded_at, supersedes_id, reason, origin) "
          "VALUES (%s,%s,%s,100,'2026-12-19',now(),NULL,'','bogus')",
          (a.pk, acc_a.pk, batch_a_open.pk))
raw_fails("holding_known_origin",
          "INSERT INTO django_app_holdingobservation "
          "(owner_id, account_id, asset_id, batch_id, quantity, effective_date, recorded_at, supersedes_id, reason, origin) "
          "VALUES (%s,%s,%s,%s,1,'2026-12-19',now(),NULL,'','bogus')",
          (a.pk, gold_a.pk, gold_asset.pk, batch_a_open.pk))

# RecurringFlow composite FK, checks, immutability, no delete/truncate.
F_INSERT = (
    "INSERT INTO django_app_recurringflow "
    "(owner_id, account_id, name, direction, amount, weekday, month_day, start_date, schedule_after, "
    " stopped_at, version, created_at, submission_key, fingerprint) "
    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL,%s,now(),%s,repeat('a',64))"
)
raw_fails("recurring_flow_account_same_owner", F_INSERT, (a.pk, acc_b.pk, "X", "add", Decimal("10"), 1, None, "2026-12-20", "2026-12-20", 1, uuid4()))
raw_fails("recurring_flow_known_direction", F_INSERT, (a.pk, acc_a.pk, "X", "transfer", Decimal("10"), 1, None, "2026-12-20", "2026-12-20", 1, uuid4()))
raw_fails("recurring_flow_amount_positive", F_INSERT, (a.pk, acc_a.pk, "X", "add", Decimal("0"), 1, None, "2026-12-20", "2026-12-20", 1, uuid4()))
raw_fails("recurring_flow_valid_schedule", F_INSERT, (a.pk, acc_a.pk, "X", "add", Decimal("10"), None, None, "2026-12-20", "2026-12-20", 1, uuid4()))
raw_fails("recurring_flow_valid_schedule", F_INSERT, (a.pk, acc_a.pk, "X", "add", Decimal("10"), 1, 15, "2026-12-20", "2026-12-20", 1, uuid4()))
raw_fails("recurring_flow_valid_schedule", F_INSERT, (a.pk, acc_a.pk, "X", "add", Decimal("10"), 8, None, "2026-12-20", "2026-12-20", 1, uuid4()))
raw_fails("recurring_flow_valid_schedule", F_INSERT, (a.pk, acc_a.pk, "X", "add", Decimal("10"), None, 29, "2026-12-20", "2026-12-20", 1, uuid4()))
raw_fails("recurring_flow_version_positive", F_INSERT, (a.pk, acc_a.pk, "X", "add", Decimal("10"), 1, None, "2026-12-20", "2026-12-20", 0, uuid4()))

f_week = create_recurring_flow(
    a, account_id=acc_a.pk, name="Hafta", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 14), submission_key=uuid4(), clock=lambda: t0,
).flow
f_month = create_recurring_flow(
    a, account_id=acc_a.pk, name="Ay", direction="add", amount="10.00",
    weekday=None, month_day=25, start_date=date(2027, 1, 25), submission_key=uuid4(), clock=lambda: t0,
).flow
raw_fails("recurring_flow_owner_submission_key", F_INSERT, (a.pk, acc_a.pk, "Dup", "add", Decimal("10"), 1, None, "2026-12-20", "2026-12-20", 1, f_week.submission_key))
raw_fails("immutable", "UPDATE django_app_recurringflow SET owner_id=%s WHERE id=%s", (b.pk, f_week.pk))
raw_fails("immutable", "UPDATE django_app_recurringflow SET account_id=%s WHERE id=%s", (acc_a2.pk, f_week.pk))
raw_fails("immutable", "UPDATE django_app_recurringflow SET submission_key=%s WHERE id=%s", (uuid4(), f_week.pk))
raw_fails("immutable", "UPDATE django_app_recurringflow SET created_at=now() WHERE id=%s", (f_week.pk,))
raw_fails("cannot be deleted", "DELETE FROM django_app_recurringflow WHERE id=%s", (f_week.pk,))
raw_fails("append-only", "TRUNCATE django_app_recurringflow CASCADE")

# Prepare real batches with movements for acc_a and acc_a2 (for posting_batch trigger checks).
m_a = record_money_flow(a, account_id=acc_a.pk, expected_version=1, direction="add", amount="10.00", submission_key=uuid4(), clock=lambda: t0)
m_a2 = record_money_flow(a, account_id=acc_a2.pk, expected_version=1, direction="add", amount="10.00", submission_key=uuid4(), clock=lambda: t0)
m_a_undo_batch = UpdateBatch.objects.create(owner=a, submission_key=uuid4(), fingerprint="b" * 64, recorded_at=t0)

O_INSERT = (
    "INSERT INTO django_app_recurringoccurrence "
    "(owner_id, flow_id, due_date, status, failure_code, resolved_at, name, direction, amount, posting_batch_id, undo_batch_id) "
    "VALUES (%s,%s,%s,%s,%s,now(),%s,%s,%s,%s,%s)"
)
# Composite same-owner FKs on occurrence.
raw_fails("recurring_occurrence_flow_same_owner", O_INSERT, (b.pk, f_week.pk, "2026-12-21", "failed", "excess", "Hafta", "add", Decimal("10"), None, None))
raw_fails("recurring_occurrence_posting_batch_same_owner", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "posted", "", "Hafta", "add", Decimal("10"), batch_b.pk, None))
raw_fails("recurring_occurrence_undo_batch_same_owner", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "undone", "", "Hafta", "add", Decimal("10"), m_a.batch.pk, batch_b.pk))
# Status consistency and domain checks.
raw_fails("recurring_occurrence_known_status", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "pending", "", "Hafta", "add", Decimal("10"), None, None))
raw_fails("recurring_occurrence_known_direction", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "failed", "excess", "Hafta", "other", Decimal("10"), None, None))
raw_fails("recurring_occurrence_amount_positive", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "failed", "excess", "Hafta", "add", Decimal("0"), None, None))
raw_fails("recurring_occurrence_status_consistency", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "failed", "", "Hafta", "add", Decimal("10"), None, None))
raw_fails("recurring_occurrence_status_consistency", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "failed", "excess", "Hafta", "add", Decimal("10"), m_a.batch.pk, None))
raw_fails("recurring_occurrence_status_consistency", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "posted", "", "Hafta", "add", Decimal("10"), None, None))
raw_fails("recurring_occurrence_status_consistency", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "posted", "excess", "Hafta", "add", Decimal("10"), m_a.batch.pk, None))
raw_fails("recurring_occurrence_status_consistency", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "posted", "", "Hafta", "add", Decimal("10"), m_a.batch.pk, m_a_undo_batch.pk))
raw_fails("recurring_occurrence_status_consistency", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "undone", "", "Hafta", "add", Decimal("10"), m_a.batch.pk, None))
raw_fails("recurring_occurrence_status_consistency", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "undone", "", "Hafta", "add", Decimal("10"), m_a.batch.pk, m_a.batch.pk))
# INSERT trigger: due_date >= start_date and > schedule_after, matches weekday/month_day, posting_batch holds flow account movement.
raw_fails("start_date", O_INSERT, (a.pk, f_month.pk, "2026-12-25", "failed", "excess", "Ay", "add", Decimal("10"), None, None))
raw_fails("schedule_after", O_INSERT, (a.pk, f_week.pk, "2026-12-14", "failed", "excess", "Hafta", "add", Decimal("10"), None, None))
raw_fails("weekday", O_INSERT, (a.pk, f_week.pk, "2026-12-22", "failed", "excess", "Hafta", "add", Decimal("10"), None, None))
raw_fails("month_day", O_INSERT, (a.pk, f_month.pk, "2027-01-26", "failed", "excess", "Ay", "add", Decimal("10"), None, None))
raw_fails("movement of the flow account", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "posted", "", "Hafta", "add", Decimal("10"), batch_a_open.pk, None))
raw_fails("movement of the flow account", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "posted", "", "Hafta", "add", Decimal("10"), m_a2.batch.pk, None))

# Valid posted occurrence, duplicate (flow, due_date), one posted->undone transition, immutability, no delete/truncate.
with connection.cursor() as c:
    c.execute(O_INSERT + " RETURNING id", (a.pk, f_week.pk, "2026-12-21", "posted", "", "Hafta", "add", Decimal("10"), m_a.batch.pk, None))
    occ_id = c.fetchone()[0]
    c.execute(O_INSERT + " RETURNING id", (a.pk, f_month.pk, "2027-01-25", "failed", "excess", "Ay", "add", Decimal("10"), None, None))
    fail_id = c.fetchone()[0]
raw_fails("recurring_occurrence_flow_due_date", O_INSERT, (a.pk, f_week.pk, "2026-12-21", "failed", "excess", "Hafta", "add", Decimal("10"), None, None))
raw_fails("append-only", "UPDATE django_app_recurringoccurrence SET name='X' WHERE id=%s", (occ_id,))
raw_fails("append-only", "UPDATE django_app_recurringoccurrence SET status='posted', failure_code='', posting_batch_id=%s WHERE id=%s", (m_a.batch.pk, fail_id))
with connection.cursor() as c:
    c.execute("UPDATE django_app_recurringoccurrence SET status='undone', undo_batch_id=%s WHERE id=%s", (m_a_undo_batch.pk, occ_id))
raw_fails("append-only", "UPDATE django_app_recurringoccurrence SET status='posted', undo_batch_id=NULL WHERE id=%s", (occ_id,))
raw_fails("append-only", "DELETE FROM django_app_recurringoccurrence WHERE id=%s", (occ_id,))
raw_fails("append-only", "TRUNCATE django_app_recurringoccurrence CASCADE")

# Migration 0008 reverses cleanly to 0007 and reapplies.
call_command("migrate", "django_app", "0007", interactive=False, verbosity=0)
call_command("migrate", interactive=False, verbosity=0)
assert BalanceObservation.objects.filter(account=acc_a).first().origin == "owner"
''')


def test_notifications_postgres_integrity_concurrency_and_migration_0009(migrated, run_pg):
    run_pg(migrated, RACE + r'''
from django.core.management import call_command
from finance_tracker.django_app.models import Notification, RecurringOccurrence
from finance_tracker.django_app.services import (
    create_recurring_flow, mark_notification_read, resolve_due_occurrences,
)

with connection.cursor() as c:
    c.execute("select conname from pg_constraint where conrelid='django_app_notification'::regclass and contype='f'")
    notif_fks = {r[0] for r in c.fetchall()}
    assert "notification_occurrence_same_owner" in notif_fks

a, b = user("a"), user("b")
t0 = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
t1 = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
t2 = datetime(2026, 12, 28, 12, 0, tzinfo=timezone.utc)
acc_a = create_savings_account(a, name="NA", unit="USD", opening_balance="100.00", submission_key=uuid4(), clock=lambda: t0).account
flow_a = create_recurring_flow(
    a, account_id=acc_a.pk, name="Aylık", direction="add", amount="25.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=lambda: t0,
).flow
flow_fail = create_recurring_flow(
    a, account_id=acc_a.pk, name="Fazla", direction="withdraw", amount="500.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=lambda: t0,
).flow

# Concurrent resolution by two threads produces exactly one notification per occurrence.
out = race([
    lambda: resolve_due_occurrences(a, clock=lambda: t1),
    lambda: resolve_due_occurrences(a, clock=lambda: t1),
])
assert all(not isinstance(r, Exception) for r in out), out
occ_posted = RecurringOccurrence.objects.get(flow=flow_a, due_date=date(2026, 12, 21))
occ_failed = RecurringOccurrence.objects.get(flow=flow_fail, due_date=date(2026, 12, 21))
assert Notification.objects.filter(owner=a).count() == 2
n_posted = Notification.objects.get(occurrence=occ_posted)
n_failed = Notification.objects.get(occurrence=occ_failed)
assert n_posted.kind == "recurring_posted" and n_failed.kind == "recurring_failed"

# Raw SQL rejections (PG order: BEFORE triggers -> CHECK -> UNIQUE -> FK).
N_INSERT = (
    "INSERT INTO django_app_notification (owner_id, kind, occurrence_id, created_at, read_at) "
    "VALUES (%s, %s, %s, now(), NULL)"
)
# Unknown kind -> CHECK constraint rejects before UNIQUE/FK.
raw_fails("notification_known_kind", N_INSERT, (a.pk, "other_kind", occ_posted.pk))
# Second notification for same occurrence -> UNIQUE constraint rejects before FK.
raw_fails("occurrence_id", N_INSERT, (a.pk, "recurring_posted", occ_posted.pk))

# Create two raw occurrences (posted & failed) without notifications to test kind-vs-status trigger and composite FK.
from finance_tracker.django_app.services import record_money_flow
acc_a.refresh_from_db()
m_raw = record_money_flow(a, account_id=acc_a.pk, expected_version=acc_a.version, direction="add", amount="1.00", submission_key=uuid4(), clock=lambda: t1)
with connection.cursor() as c:
    c.execute(
        "INSERT INTO django_app_recurringoccurrence "
        "(owner_id, flow_id, due_date, status, failure_code, resolved_at, name, direction, amount, posting_batch_id, undo_batch_id) "
        "VALUES (%s,%s,'2026-12-28','posted','',now(),'Aylık','add',25,%s,NULL) RETURNING id",
        (a.pk, flow_a.pk, m_raw.batch.pk),
    )
    raw_posted_id = c.fetchone()[0]
    c.execute(
        "INSERT INTO django_app_recurringoccurrence "
        "(owner_id, flow_id, due_date, status, failure_code, resolved_at, name, direction, amount, posting_batch_id, undo_batch_id) "
        "VALUES (%s,%s,'2026-12-28','failed','excess',now(),'Fazla','withdraw',500,NULL,NULL) RETURNING id",
        (a.pk, flow_fail.pk),
    )
    raw_failed_id = c.fetchone()[0]

# Foreign-owner occurrence without a notification -> composite FK rejects (trigger passes on owner mismatch, UNIQUE passes).
raw_fails("notification_occurrence_same_owner", N_INSERT, (b.pk, "recurring_posted", raw_posted_id))
# Kind-vs-status mismatch -> BEFORE INSERT trigger rejects.
raw_fails("notification kind must match occurrence status", N_INSERT, (a.pk, "recurring_failed", raw_posted_id))
raw_fails("notification kind must match occurrence status", N_INSERT, (a.pk, "recurring_posted", raw_failed_id))

# Append-only except setting read_at NULL -> non-null once; immutable fields; no DELETE/TRUNCATE.
raw_fails("append-only", "UPDATE django_app_notification SET kind='recurring_failed', read_at=now() WHERE id=%s", (n_posted.pk,))
raw_fails("append-only", "UPDATE django_app_notification SET owner_id=%s, read_at=now() WHERE id=%s", (b.pk, n_posted.pk))
raw_fails("append-only", "UPDATE django_app_notification SET occurrence_id=%s, read_at=now() WHERE id=%s", (raw_posted_id, n_posted.pk))
raw_fails("append-only", "UPDATE django_app_notification SET created_at=now(), read_at=now() WHERE id=%s", (n_posted.pk,))
raw_fails("append-only", "UPDATE django_app_notification SET read_at=NULL WHERE id=%s", (n_posted.pk,))
mark_notification_read(a, n_posted.pk, clock=lambda: t2)
raw_fails("append-only", "UPDATE django_app_notification SET read_at=now() WHERE id=%s", (n_posted.pk,))
raw_fails("append-only", "UPDATE django_app_notification SET read_at=NULL WHERE id=%s", (n_posted.pk,))
raw_fails("append-only", "DELETE FROM django_app_notification WHERE id=%s", (n_posted.pk,))
raw_fails("append-only", "TRUNCATE django_app_notification CASCADE")

# Migration 0009 reverses cleanly to 0008 and reapplies.
call_command("migrate", "django_app", "0008", interactive=False, verbosity=0)
with connection.cursor() as c:
    c.execute("select count(*) from pg_proc where proname in ('ft_notification_insert', 'ft_notification_append_only', 'ft_append_only')")
    assert c.fetchone()[0] == 1  # only ft_append_only from 0002 stays
call_command("migrate", interactive=False, verbosity=0)
with connection.cursor() as c:
    c.execute("select count(*) from pg_proc where proname in ('ft_notification_insert', 'ft_notification_append_only')")
    assert c.fetchone()[0] == 2
''')


def test_price_observations_postgres_integrity_concurrency_and_migration_0010(migrated, run_pg):
    run_pg(migrated, RACE + r'''
from django.core.management import call_command
from finance_tracker.django_app.models import Asset, PriceObservation, UpdateBatch
from finance_tracker.django_app.services import (
    CurrencyLockedError, UpdateError, get_or_create_asset, record_price, set_reporting_currency,
)

with connection.cursor() as c:
    c.execute("select conname from pg_constraint where conrelid='django_app_priceobservation'::regclass and contype='f'")
    price_fks = {r[0] for r in c.fetchall()}
    assert {"price_asset_same_owner", "price_batch_same_owner", "price_supersedes_same_chain"} <= price_fks

a, b = user("a"), user("b")
set_reporting_currency(a, "USD")
set_reporting_currency(b, "USD")
t0 = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
d0 = date(2026, 12, 20)
create_savings_account(a, name="A EUR", unit="EUR", opening_balance="10.00", submission_key=uuid4(), clock=lambda: t0)
create_savings_account(a, name="A Gold", unit="gold", opening_balance="1", submission_key=uuid4(), clock=lambda: t0)
create_savings_account(b, name="B EUR", unit="EUR", opening_balance="10.00", submission_key=uuid4(), clock=lambda: t0)
eur_a = Asset.objects.get(owner=a, kind="currency", currency="EUR", unit="", karat=0)
gold_a = Asset.objects.get(owner=a, kind="gold", currency="", unit="gram", karat=0)
eur_b = Asset.objects.get(owner=b, kind="currency", currency="EUR", unit="", karat=0)

# Unheld asset is rejected with not_found.
unheld_try = get_or_create_asset(a, kind="currency", currency="TRY")
err_unheld = rejects(lambda: record_price(
    a, asset_id=unheld_try.pk, expected_latest_id=0, unit_price="0.03",
    effective_date=d0, submission_key=uuid4(), clock=lambda: t0,
), UpdateError)
assert err_unheld.code == "not_found"

# Two concurrent prices for one asset with the same expected_latest_id: one succeeds, one is stale.
out = race([
    lambda: record_price(a, asset_id=eur_a.pk, expected_latest_id=0, unit_price="1.1",
                         effective_date=d0, submission_key=uuid4(), clock=lambda: t0),
    lambda: record_price(a, asset_id=eur_a.pk, expected_latest_id=0, unit_price="1.2",
                         effective_date=d0, submission_key=uuid4(), clock=lambda: t0),
])
wins = [r for r in out if not isinstance(r, Exception)]
fails = [r for r in out if isinstance(r, UpdateError)]
assert len(wins) == 1 and len(fails) == 1 and fails[0].code == "stale", out
root = wins[0].price

# Currency stays locked once a held asset has a price (covered by existing account currency lock).
rejects(lambda: set_reporting_currency(a, "EUR"), CurrencyLockedError)
raw_fails("reporting currency is fixed",
          "UPDATE django_app_usersettings SET reporting_currency='EUR', minor_unit_scale=2 WHERE owner_id=%s", (a.pk,))

# Same-key concurrent replay commits once.
rep_key = uuid4()
rep_out = race([
    lambda: record_price(b, asset_id=eur_b.pk, expected_latest_id=0, unit_price="1.15",
                         effective_date=d0, submission_key=rep_key, clock=lambda: t0),
    lambda: record_price(b, asset_id=eur_b.pk, expected_latest_id=0, unit_price="1.15",
                         effective_date=d0, submission_key=rep_key, clock=lambda: t0),
])
assert all(not isinstance(r, Exception) for r in rep_out), rep_out
assert sum(r.created for r in rep_out) == 1
batch_a = root.batch
batch_b = rep_out[0].batch

P_INSERT = (
    "INSERT INTO django_app_priceobservation "
    "(owner_id, asset_id, batch_id, unit_price, effective_date, recorded_at, supersedes_id, reason) "
    "VALUES (%s,%s,%s,%s,%s,now(),%s,%s)"
)
# Foreign-owner asset and batch rejected by composite FKs.
raw_fails("price_asset_same_owner", P_INSERT, (a.pk, eur_b.pk, batch_a.pk, Decimal("1.5"), "2026-12-19", None, ""))
raw_fails("price_batch_same_owner", P_INSERT, (a.pk, eur_a.pk, batch_b.pk, Decimal("1.5"), "2026-12-19", None, ""))
# Non-positive price rejected by CHECK.
raw_fails("price_unit_price_positive", P_INSERT, (a.pk, eur_a.pk, batch_a.pk, Decimal("0"), "2026-12-19", None, ""))
raw_fails("price_unit_price_positive", P_INSERT, (a.pk, eur_a.pk, batch_a.pk, Decimal("-1"), "2026-12-19", None, ""))
# Second root for same asset+date rejected.
raw_fails("price_one_root_per_date", P_INSERT, (a.pk, eur_a.pk, batch_a.pk, Decimal("1.5"), d0, None, ""))
# Chain FK: successor cannot change asset, date, or owner.
raw_fails("price_supersedes_same_chain", P_INSERT, (a.pk, gold_a.pk, batch_a.pk, Decimal("1.5"), d0, root.pk, "Fiyat düzeltmesi"))
raw_fails("price_supersedes_same_chain", P_INSERT, (a.pk, eur_a.pk, batch_a.pk, Decimal("1.5"), "2026-12-19", root.pk, "Fiyat düzeltmesi"))
raw_fails("price_supersedes_same_chain", P_INSERT, (b.pk, eur_b.pk, batch_b.pk, Decimal("1.5"), d0, root.pk, "Fiyat düzeltmesi"))
# Correction requires reason; loop/newer supersedes rejected.
raw_fails("price_correction_reason", P_INSERT, (a.pk, eur_a.pk, batch_a.pk, Decimal("1.5"), d0, root.pk, ""))
P_LOOP = (
    "INSERT INTO django_app_priceobservation "
    "(id, owner_id, asset_id, batch_id, unit_price, effective_date, recorded_at, supersedes_id, reason) "
    "VALUES (%s,%s,%s,%s,1,%s,now(),%s,%s)"
)
raw_fails("price_supersedes_older", P_LOOP, (910000, a.pk, gold_a.pk, batch_a.pk, "2026-12-18", 910000, "loop"))
with connection.cursor() as c:
    c.execute(P_LOOP, (910100, a.pk, gold_a.pk, batch_a.pk, "2026-12-17", None, ""))
raw_fails("price_supersedes_older", P_LOOP, (910050, a.pk, gold_a.pk, batch_a.pk, "2026-12-17", 910100, "loop"))

# Append-only: UPDATE, DELETE, TRUNCATE rejected.
raw_fails("append-only", "UPDATE django_app_priceobservation SET unit_price = 9 WHERE id=%s", (root.pk,))
raw_fails("append-only", "DELETE FROM django_app_priceobservation WHERE id=%s", (root.pk,))
raw_fails("append-only", "TRUNCATE django_app_priceobservation CASCADE")

# Migration 0010 reverses cleanly to 0009 and reapplies.
call_command("migrate", "django_app", "0009", interactive=False, verbosity=0)
with connection.cursor() as c:
    c.execute("select to_regclass('django_app_priceobservation')")
    assert c.fetchone()[0] is None
call_command("migrate", interactive=False, verbosity=0)
with connection.cursor() as c:
    c.execute("select to_regclass('django_app_priceobservation')")
    assert c.fetchone()[0] is not None
''')


FETCH = RACE + r'''
import time
from datetime import timedelta
from django.test import override_settings
from finance_tracker.django_app.models import Asset, PriceObservation
from finance_tracker.django_app.services import record_price, refresh_prices
override_settings(PRICE_PROVIDER="frankfurter").enable()
FETCH_RATES = "finance_tracker.django_app.price_provider.fetch_rates"
a = user("a")
set_reporting_currency(a, "TRY")
account(a, "Euro", "10.00", "EUR")
eur = Asset.objects.get(owner=a, currency="EUR")
def prices():
    return list(PriceObservation.objects.filter(owner=a).order_by("pk").values_list("unit_price", "source", "reason"))
def round_times():
    row = UserSettings.objects.get(owner=a)
    return row.prices_checked_at, row.prices_succeeded_at
def blocked():
    with connection.cursor() as c:
        c.execute("select pg_stat_clear_snapshot()")  # a transaction otherwise keeps its first view of activity
        c.execute("select count(*) from pg_stat_activity where datname=current_database() and wait_event_type='Lock'")
        return c.fetchone()[0]
'''


def test_two_refreshes_that_claim_at_the_same_moment_make_one_round(migrated, run_pg):
    run_pg(migrated, FETCH + r'''
calls = []
def fetch(base, quote, start, end):
    calls.append(connection.in_atomic_block)
    return {TODAY: Decimal("45")}
with patch(FETCH_RATES, fetch):
    # Both have read the settings and wait on the claim when the row is released.
    with transaction.atomic():
        UserSettings.objects.select_for_update().get(owner=a)
        threads = [in_thread(lambda: refresh_prices(a, clock=clock)) for _ in range(2)]
        deadline = time.time() + 15
        while blocked() < 2:
            assert time.time() < deadline, [box for _, box in threads]
            time.sleep(0.05)
    [thread.join(30) for thread, _ in threads]
assert calls == [False], calls
assert sorted(box["value"] for _, box in threads) == ["recent", "saved"], threads
assert prices() == [(Decimal("45"), "api", "")] and round_times() == (NOW, NOW)
''')


def test_no_lock_is_held_during_the_call_and_the_fetched_price_wins(migrated, run_pg):
    run_pg(migrated, FETCH + r'''
started, release, calls = threading.Event(), threading.Event(), []
def fetch(base, quote, start, end):
    calls.append(connection.in_atomic_block)
    started.set()
    assert release.wait(30)
    return {TODAY: Decimal("45")}
with patch(FETCH_RATES, fetch):
    thread, box = in_thread(lambda: refresh_prices(a, clock=clock))
    assert started.wait(15)
    # While the call is still open: another tab makes no call, and a manual price for the same date is accepted.
    assert refresh_prices(a, clock=clock) == "recent"
    with connection.cursor() as c:
        c.execute("SET lock_timeout = '3s'")
    record_price(a, asset_id=eur.pk, expected_latest_id=0, unit_price="44", effective_date=TODAY,
                 submission_key=uuid4(), clock=clock)
    release.set(); thread.join(30)
assert box["value"] == "saved" and calls == [False], (box, calls)
assert prices() == [(Decimal("44"), "manual", ""), (Decimal("45"), "api", "API fiyatı")]
assert round_times() == (NOW, NOW)
''')


def test_a_round_that_was_overtaken_waits_for_the_lock_and_then_writes_nothing(migrated, run_pg):
    run_pg(migrated, FETCH + r'''
newer = NOW + timedelta(seconds=61)
started, release, answers = threading.Event(), threading.Event(), {}
def fetch(base, quote, start, end):
    if threading.current_thread() is not threading.main_thread():
        started.set()
        assert release.wait(30)
        return {TODAY: Decimal("45")}
    return {TODAY: Decimal("46")}
with patch(FETCH_RATES, fetch):
    thread, box = in_thread(lambda: refresh_prices(a, clock=clock))
    assert started.wait(15)
    # The newer round has claimed and holds the asset lock; the older one must look again after it gets the lock.
    with transaction.atomic():
        Asset.objects.select_for_update().get(pk=eur.pk)
        release.set()
        deadline = time.time() + 15
        while not blocked():
            assert time.time() < deadline, box
            time.sleep(0.05)
        assert UserSettings.objects.filter(owner=a).update(prices_checked_at=newer) == 1
    thread.join(30)
assert box["value"] == "recent" and prices() == [] and round_times() == (newer, None), box
with patch(FETCH_RATES, return_value={TODAY: Decimal("46")}):
    assert refresh_prices(a, clock=lambda: newer + timedelta(hours=1)) == "saved"
assert prices() == [(Decimal("46"), "api", "")]
''')


def test_price_source_integrity_and_migration_0011_with_rows(migrated, run_pg):
    run_pg(migrated, FETCH + r'''
from django.core.management import call_command
record_price(a, asset_id=eur.pk, expected_latest_id=0, unit_price="44.12345678", effective_date=TODAY,
             submission_key=uuid4(), clock=clock)
with patch(FETCH_RATES, return_value={TODAY: Decimal("45")}):
    assert refresh_prices(a, clock=clock) == "saved"
batch = PriceObservation.objects.filter(owner=a).first().batch
SOURCE_INSERT = ("INSERT INTO django_app_priceobservation "
                 "(owner_id, asset_id, batch_id, unit_price, effective_date, recorded_at, reason, source) "
                 "VALUES (%s,%s,%s,1,%s,now(),'',%s)")
raw_fails("price_known_source", SOURCE_INSERT, (a.pk, eur.pk, batch.pk, "2026-12-01", "other"))
def columns():
    with connection.cursor() as c:
        c.execute("select id, unit_price, effective_date, recorded_at, supersedes_id, reason "
                  "from django_app_priceobservation order by id")
        return c.fetchall()
def append_only():
    raw_fails("append-only", "UPDATE django_app_priceobservation SET reason='x'")
    raw_fails("append-only", "DELETE FROM django_app_priceobservation")
    raw_fails("append-only", "TRUNCATE django_app_priceobservation CASCADE")
before = columns()
append_only()
call_command("migrate", "django_app", "0010", interactive=False, verbosity=0)
assert columns() == before
append_only()
call_command("migrate", interactive=False, verbosity=0)
assert columns() == before
append_only()
# Rows written before 0011 count as manual, and so does an insert that names no source.
assert {source for _, source, _ in prices()} == {"manual"} and round_times() == (None, None)
''')


SNAPSHOT = RACE + r'''
import time
from datetime import timedelta
from finance_tracker.django_app import services
from finance_tracker.django_app.models import (
    Asset, HoldingObservation, MovementConfirmation, PriceObservation, SnapshotLine, WealthSnapshot)
from finance_tracker.django_app.services import (
    HoldingChange, capture_snapshots, compare_snapshots, confirm_interval, record_money_flow, record_price)
def wealth(name):
    """100.00 TRY and 10 EUR x 45 = 550.00 on 10 December."""
    owner = user(name)
    set_reporting_currency(owner, "TRY")
    cash, euro = account(owner, "TL", "100.00", "TRY"), account(owner, "Euro", "10.00", "EUR")
    eur = Asset.objects.get(owner=owner, currency="EUR")
    record_price(owner, asset_id=eur.pk, expected_latest_id=0, unit_price="45", effective_date=TODAY,
                 submission_key=uuid4(), clock=clock)
    return owner, cash, euro, eur
def subtotals(owner):
    return list(WealthSnapshot.objects.filter(owner=owner).order_by("pk").values_list("as_of_date", "subtotal_minor"))
'''


def test_a_commit_between_two_queries_of_a_capture_cannot_mix_versions(migrated, run_pg):
    run_pg(migrated, SNAPSHOT + r'''
def capture_with_a_commit_inside(name, isolation, table, write):
    owner, *rest = wealth(name)
    fired = []
    def between(execute, sql, params, many, context):
        if sql.startswith("SET TRANSACTION"):
            sql = sql.replace("REPEATABLE READ", isolation)
        elif f'FROM "django_app_{table}"' in sql and not fired:
            thread, box = in_thread(lambda: write(owner, *rest))
            thread.join(30)
            fired.append(box["value"])
        return execute(sql, params, many, context)
    with connection.execute_wrapper(between):
        capture_snapshots(owner, clock=clock)
    assert len(fired) == 1 and not isinstance(fired[0], Exception), fired
    return owner
def exchange(owner, cash, euro, eur):
    """One commit moves 50 TRY into 1 EUR after the capture read the cash and before it reads the holdings."""
    return record_balance_update(owner, changes=[
        BalanceChange(cash.pk, 1, "50.00", TODAY, "Düzeltme"),
        BalanceChange(euro.pk, 1, None, TODAY, "Düzeltme", (HoldingChange(eur.pk, "11"),)),
    ], submission_key=uuid4(), clock=clock)
def reprice(owner, cash, euro, eur):
    latest = PriceObservation.objects.get(asset=eur).pk
    return record_price(owner, asset_id=eur.pk, expected_latest_id=latest, unit_price="46", effective_date=TODAY,
                        submission_key=uuid4(), clock=clock)
# The account rows changed meanwhile, so PostgreSQL refuses the stale point; the next read saves the new state.
owner = capture_with_a_commit_inside("a", "REPEATABLE READ", "holdingobservation", exchange)
assert subtotals(owner) == [], subtotals(owner)
capture_snapshots(owner, clock=clock)
assert subtotals(owner) == [(TODAY, 54500)]  # 50 + 11 x 45
# The same steps with the default isolation save a total that never existed: 100 + 11 x 45.
owner = capture_with_a_commit_inside("b", "READ COMMITTED", "holdingobservation", exchange)
assert subtotals(owner) == [(TODAY, 59500)], subtotals(owner)
# A price commit touches no account: the point keeps the one state it started with, and the next read revises it.
owner = capture_with_a_commit_inside("c", "REPEATABLE READ", "priceobservation", reprice)
assert subtotals(owner) == [(TODAY, 55000)], subtotals(owner)
capture_snapshots(owner, clock=clock)
assert subtotals(owner) == [(TODAY, 55000), (TODAY, 56000)]  # 100 + 10 x 46
''')


def test_a_commit_between_two_files_of_an_export_cannot_mix_versions(migrated, run_pg):
    run_pg(migrated, SNAPSHOT + r'''
import csv, io, zipfile
from finance_tracker.django_app.exports import export_archive
def export_with_a_commit_inside(name, isolation):
    """One commit moves 50 TRY into 1 EUR after the export read the cash and before it reads the holdings."""
    owner, cash, euro, eur = wealth(name)
    fired = []
    def exchange():
        return record_balance_update(owner, changes=[
            BalanceChange(cash.pk, 1, "50.00", TODAY, "Düzeltme"),
            BalanceChange(euro.pk, 1, None, TODAY, "Düzeltme", (HoldingChange(eur.pk, "11"),)),
        ], submission_key=uuid4(), clock=clock)
    def between(execute, sql, params, many, context):
        if sql.startswith("SET TRANSACTION"):
            sql = sql.replace("REPEATABLE READ", isolation)
        elif 'FROM "django_app_holdingobservation"' in sql and not fired:
            thread, box = in_thread(exchange)
            thread.join(30)
            fired.append(box["value"])
        return execute(sql, params, many, context)
    with connection.execute_wrapper(between):
        first = exported(owner)
    assert len(fired) == 1 and not isinstance(fired[0], Exception), fired
    return first, exported(owner)
def exported(owner):
    with zipfile.ZipFile(io.BytesIO(export_archive(owner, clock=clock))) as bundle:
        return [[(row[column], row["durum"]) for row in csv.DictReader(io.StringIO(bundle.read(name).decode("utf-8-sig"), newline=""))]
                for name, column in (("bakiyeler.csv", "tutar"), ("miktarlar.csv", "miktar"))]
OLD = [[("100.00", "gecerli")], [("10", "gecerli")]]
NEW = [[("100.00", "eski_surum"), ("50.00", "gecerli")], [("10", "eski_surum"), ("11", "gecerli")]]
assert export_with_a_commit_inside("a", "REPEATABLE READ") == (OLD, NEW)
# The same steps with the default isolation give files that never belonged together.
assert export_with_a_commit_inside("b", "READ COMMITTED") == ([OLD[0], NEW[1]], NEW)
''')


def test_two_concurrent_captures_leave_one_point(migrated, run_pg):
    run_pg(migrated, SNAPSHOT + r'''
owner, cash, *_ = wealth("a")
def both(when):
    """Both transactions have read everything before either one inserts."""
    ready, inserts = threading.Barrier(2, timeout=30), []
    def meet(execute, sql, params, many, context):
        if sql.startswith('INSERT INTO "django_app_wealthsnapshot"'):
            inserts.append(1)
            ready.wait()
        return execute(sql, params, many, context)
    def job():
        with connection.execute_wrapper(meet):
            return capture_snapshots(owner, clock=when)
    assert race([job, job]) == [None, None] and len(inserts) == 2
both(clock)
assert subtotals(owner) == [(TODAY, 55000)] and SnapshotLine.objects.count() == 2
# The same for a new revision of today, and for several dates at once after an absence over a month end.
record_money_flow(owner, account_id=cash.pk, expected_version=1, direction="add", amount="1.00", submission_key=uuid4(), clock=clock)
both(clock)
assert subtotals(owner) == [(TODAY, 55000), (TODAY, 55100)] and SnapshotLine.objects.count() == 4
later = lambda: datetime(2027, 1, 20, 12, 0, tzinfo=timezone.utc)
both(later)
assert subtotals(owner)[2:] == [(date(2026, 12, 31), 55100), (date(2027, 1, 20), 55100)] and SnapshotLine.objects.count() == 8
# A duplicate line is a defect, not a lost race: it must not end the history in silence.
real = services._new_snapshot
def doubled(*args, **kwargs):
    snapshot, lines = real(*args, **kwargs)
    return snapshot, lines + [SnapshotLine(**{f.name: getattr(lines[0], f.name) for f in SnapshotLine._meta.concrete_fields if f.name not in ("id", "snapshot")})]
with patch("finance_tracker.django_app.services._new_snapshot", doubled):
    rejects(lambda: capture_snapshots(owner, clock=lambda: datetime(2027, 1, 21, 12, 0, tzinfo=timezone.utc)), IntegrityError, "snapshotline_one_cash_line")
assert len(subtotals(owner)) == 4
# A capture inside a caller's transaction would run at the wrong isolation level.
def nested():
    with transaction.atomic():
        capture_snapshots(owner, clock=clock)
rejects(nested, RuntimeError)
''')


def test_history_is_append_only_same_owner_and_migration_0012_reapplies(migrated, run_pg):
    run_pg(migrated, SNAPSHOT + r'''
from django.core.management import call_command
owner, cash, euro, eur = wealth("a"); other, other_cash, other_euro, other_eur = wealth("b")
next_day = lambda: NOW + timedelta(days=1)
for who in (owner, other):
    capture_snapshots(who, clock=clock); capture_snapshots(who, clock=next_day)
start, end = TODAY, TODAY + timedelta(days=1)
def confirm():
    digest = compare_snapshots(owner, start=start, end=end, clock=next_day)["digest"]
    return confirm_interval(owner, start=start, end=end, expected_digest=digest, clock=next_day)
rows = race([confirm, confirm])  # a double click
assert rows[0].pk == rows[1].pk and MovementConfirmation.objects.count() == 1, rows
assert compare_snapshots(owner, start=start, end=end, clock=next_day)["attribution"].residual_minor == 0

for table in ("wealthsnapshot", "snapshotline", "movementconfirmation"):
    raw_fails("append-only", f"UPDATE django_app_{table} SET id = id")
    raw_fails("append-only", f"DELETE FROM django_app_{table}")
    raw_fails("append-only", f"TRUNCATE django_app_{table} CASCADE")

def copy(table, source, **changes):
    """Insert a copy of a row with some columns replaced, past the services."""
    with connection.cursor() as c:
        c.execute("select column_name from information_schema.columns where table_name=%s and column_name<>'id' order by ordinal_position", [table])
        names = [name for name, in c.fetchall()]
    return (f"INSERT INTO {table} ({', '.join(names)}) SELECT {', '.join('%s' if n in changes else n for n in names)} FROM {table} WHERE id=%s",
            [changes[n] for n in names if n in changes] + [source])
SNAP, LINE, CONF = "django_app_wealthsnapshot", "django_app_snapshotline", "django_app_movementconfirmation"
first, last = WealthSnapshot.objects.filter(owner=owner).order_by("pk")
theirs = WealthSnapshot.objects.filter(owner=other).order_by("pk").first()
cash_line = SnapshotLine.objects.get(snapshot=first, account=cash); held_line = SnapshotLine.objects.get(snapshot=first, account=euro)
raw_fails("snapshot_one_root_per_date", *copy(SNAP, first.pk))
raw_fails("snapshot_supersedes_same_chain", *copy(SNAP, first.pk, supersedes_id=theirs.pk))
raw_fails("snapshot_supersedes_same_chain", *copy(SNAP, last.pk, supersedes_id=first.pk))  # another date
with connection.cursor() as c:  # an empty point, so the line copies meet no unique rule first
    c.execute(*copy(SNAP, first.pk, as_of_date=date(2026, 1, 1)))
empty = WealthSnapshot.objects.get(owner=owner, as_of_date=date(2026, 1, 1)).pk
raw_fails("snapshotline_snapshot_same_owner", *copy(LINE, cash_line.pk, snapshot_id=theirs.pk))
raw_fails("snapshotline_account_same_owner", *copy(LINE, cash_line.pk, snapshot_id=empty, account_id=other_cash.pk))
raw_fails("snapshotline_asset_same_owner", *copy(LINE, held_line.pk, snapshot_id=empty, asset_id=other_eur.pk))
raw_fails("snapshotline_balance_same_source", *copy(LINE, cash_line.pk, snapshot_id=empty, balance_observation_id=BalanceObservation.objects.get(account=other_cash).pk))
raw_fails("snapshotline_holding_same_source", *copy(LINE, held_line.pk, snapshot_id=empty, holding_observation_id=HoldingObservation.objects.get(account=other_euro).pk))
raw_fails("snapshotline_price_same_source", *copy(LINE, held_line.pk, snapshot_id=empty, price_observation_id=PriceObservation.objects.get(asset=other_eur).pk))
raw_fails("confirmation_start_same_owner", *copy(CONF, rows[0].pk, start_snapshot_id=theirs.pk))
raw_fails("confirmation_end_same_owner", *copy(CONF, rows[0].pk, end_snapshot_id=theirs.pk))
raw_fails("confirmation_once", *copy(CONF, rows[0].pk))
with connection.cursor() as c:
    c.execute(*copy(LINE, cash_line.pk, snapshot_id=empty)); c.execute(*copy(LINE, held_line.pk, snapshot_id=empty))

before = [list(model.objects.order_by("pk").values()) for model in (Account, BalanceObservation, HoldingObservation, PriceObservation)]
call_command("migrate", "django_app", "0011", interactive=False, verbosity=0)
with connection.cursor() as c:
    c.execute("select count(*) from pg_tables where tablename in (%s,%s,%s)", [SNAP, LINE, CONF]); assert c.fetchone()[0] == 0
call_command("migrate", interactive=False, verbosity=0)
assert [list(model.objects.order_by("pk").values()) for model in (Account, BalanceObservation, HoldingObservation, PriceObservation)] == before
assert WealthSnapshot.objects.count() == 0
capture_snapshots(owner, clock=clock); raw_fails("append-only", f"DELETE FROM {SNAP}")
''')


def test_goals_postgres_integrity_concurrency_and_migration_0013(migrated, run_pg):
    run_pg(migrated, RACE + r'''
from django.core.management import call_command
from finance_tracker.django_app.goals import close_goal, create_goal, update_goal
from finance_tracker.django_app.models import Goal
a, b = user("a"), user("b"); account(a); account(b)
DAY = date(2027, 6, 1)
def make(target="500.00", key=None, name="Tatil"):
    return create_goal(a, name=name, target=target, target_date=DAY, submission_key=key or uuid4(), clock=clock)

# A double click makes one goal; the same key with another amount is refused.
key = uuid4()
out = race([lambda: make(key=key)] * 6)
assert all(not isinstance(r, Exception) for r in out), out
assert sum(r.created for r in out) == 1 and len({r.goal.pk for r in out}) == 1 and Goal.objects.count() == 1
key = uuid4()
out = race([lambda: make("1.00", key), lambda: make("2.00", key)])
assert sorted(getattr(r, "code", "saved") for r in out) == ["key_conflict", "saved"], out

# An edit and a close from one version: one wins, the other gets a normal error.
item = make().goal
out = race([lambda: update_goal(a, goal_id=item.pk, expected_version=1, name="Ev", target="1.00", target_date=DAY),
            lambda: close_goal(a, goal_id=item.pk, expected_version=1, clock=clock)])
assert sum(isinstance(r, UpdateError) for r in out) == 1 and sum(isinstance(r, Goal) for r in out) == 1, out
item.refresh_from_db(); assert item.version == 2
done = make().goal
out = race([lambda: close_goal(a, goal_id=done.pk, expected_version=1, clock=clock)] * 2)
assert all(isinstance(r, Goal) and r.version == 2 for r in out), out

live = make(name="Açık").goal
INSERT_GOAL = ("INSERT INTO django_app_goal (owner_id, name, target_minor, target_date, version, created_at, submission_key, fingerprint) "
               "VALUES (%s,'X',%s,'2027-06-01',%s,now(),%s,'f')")
raw_fails("goal_target_range", INSERT_GOAL, (a.pk, 0, 1, uuid4()))
raw_fails("goal_target_range", INSERT_GOAL, (a.pk, -1, 1, uuid4()))
raw_fails("out of range", INSERT_GOAL, (a.pk, 2**63, 1, uuid4()))
raw_fails("goal_version_positive", INSERT_GOAL, (a.pk, 1, 0, uuid4()))
raw_fails("goal_owner_submission_key", INSERT_GOAL, (a.pk, 1, 1, live.submission_key))
for change, value in (("owner_id", b.pk), ("submission_key", uuid4()), ("fingerprint", "0" * 64), ("created_at", NOW.replace(year=2025))):
    raw_fails("immutable", f"UPDATE django_app_goal SET {change}=%s WHERE id=%s", (value, live.pk))
for change in ("name='X'", "closed_at=NULL", "target_minor=1", "version=9"):
    raw_fails("closed goal", f"UPDATE django_app_goal SET {change} WHERE id=%s", (done.pk,))
raw_fails("cannot be deleted", "DELETE FROM django_app_goal WHERE id=%s", (live.pk,))
raw_fails("append-only", "TRUNCATE django_app_goal CASCADE")

call_command("migrate", "django_app", "0012", interactive=False, verbosity=0)
call_command("migrate", interactive=False, verbosity=0)
assert Goal.objects.count() == 0 and Account.objects.count() == 2
item = make().goal
raw_fails("cannot be deleted", "DELETE FROM django_app_goal WHERE id=%s", (item.pk,))
''')


def test_goal_links_postgres_integrity_concurrency_and_migration_0014(migrated, run_pg):
    run_pg(migrated, RACE + r'''
from django.core.management import call_command
from finance_tracker.django_app.goals import close_goal, create_goal, set_goal_accounts
from finance_tracker.django_app.models import Goal, GoalAccountLink
a, b = user("a"), user("b"); main, free, theirs = account(a, "Z"), account(a, "B"), account(b)
def make(owner=a, name="Tatil"):
    return create_goal(owner, name=name, target="500.00", target_date=date(2027, 6, 1), submission_key=uuid4(), clock=clock).goal
def link(goal, *accounts, version=1, owner=a):
    return set_goal_accounts(owner, goal_id=goal.pk, expected_version=version, account_ids=[acc.pk for acc in accounts], clock=clock)
def close(goal, version): return close_goal(a, goal_id=goal.pk, expected_version=version, clock=clock)
def active(): return set(GoalAccountLink.objects.filter(released_at=None).values_list("goal_id", "account_id"))
def codes(out): return sorted(getattr(r, "code", "saved") if isinstance(r, (Goal, UpdateError)) else repr(r) for r in out)

# Two goals want one account: one gets it, the other a normal error that names the winner.
first, second = make(), make(name="Ev")
out = race([lambda: link(first, main), lambda: link(second, main)])
assert codes(out) == ["linked", "saved"] and len(active()) == 1, out
winner = next(r for r in out if isinstance(r, Goal)); assert winner.name in str(next(r for r in out if isinstance(r, UpdateError)))
# A double click links once; two different sets of one version cannot both be saved.
both = make(); out = race([lambda: link(both, free)] * 4)
assert codes(out) == ["saved"] * 4 and all(r.version == 2 for r in out) and GoalAccountLink.objects.filter(goal=both).count() == 1, out
close(both, 2); close(winner, 2); assert active() == set()
third = make(); out = race([lambda: link(third, main), lambda: link(third, free)])
assert codes(out) == ["saved", "stale"] and len(active()) == 1, out
close(third, 2)

# Two accounts asked for in opposite order: the locks are taken by pk, so the loser is refused and nothing deadlocks.
one, two = make(), make(name="Ev")
out = race([lambda: link(one, main, free), lambda: link(two, free, main)])
assert codes(out) == ["linked", "saved"] and len(active()) == 2, out
close(Goal.objects.get(pk=next(iter(active()))[0]), 2); assert active() == set()

# Closing races linking: no closed goal keeps an active link.
for _ in range(4):
    goal = make(); link(goal, main)
    out = race([lambda: close(goal, 2), lambda: link(goal, main, free, version=2)])
    assert sum(isinstance(r, Goal) for r in out) == 1 and sum(isinstance(r, UpdateError) for r in out) == 1, out
    goal.refresh_from_db()
    if goal.closed_at is None:
        assert active() == {(goal.pk, main.pk), (goal.pk, free.pk)}; close(goal, 3)
    assert active() == set()

# A link that waits for another write locks by pk like that write, so there is no deadlock, and sees the account it archived.
goal = make()
locked, go = threading.Event(), threading.Event()
def archive():
    with transaction.atomic():
        Account.objects.select_for_update().get(pk=main.pk)
        locked.set(); assert go.wait(20)
        Account.objects.filter(pk=free.pk).update(archived_at=NOW)
holder, held = in_thread(archive); assert locked.wait(20)
thread, box = in_thread(lambda: link(goal, main, free)); wait_blocked(); go.set()
holder.join(20); thread.join(20); assert held["value"] is None and isinstance(box["value"], UpdateError) and "arşivde" in str(box["value"]), box
Account.objects.filter(pk=free.pk).update(archived_at=None)

INSERT_LINK = "INSERT INTO django_app_goalaccountlink (owner_id, goal_id, account_id, created_at) VALUES (%s,%s,%s,now())"
raw_fails("goal_link_goal_same_owner", INSERT_LINK, (b.pk, goal.pk, theirs.pk))
raw_fails("goal_link_account_same_owner", INSERT_LINK, (a.pk, goal.pk, theirs.pk))
link(goal, main); row = GoalAccountLink.objects.get(goal=goal)
raw_fails("goal_link_one_active_per_account", INSERT_LINK, (a.pk, make().pk, main.pk))
UPDATE = "UPDATE django_app_goalaccountlink SET {} WHERE id=%s"
for change in ("owner_id=%s" % b.pk, "goal_id=%s" % first.pk, "account_id=%s" % free.pk, "created_at=now()", "id=9999"):
    raw_fails("append-only", UPDATE.format(change + ", released_at=now()"), (row.pk,))
raw_fails("append-only", UPDATE.format("released_at=NULL"), (row.pk,))
link(goal, version=2)  # the one allowed change
for change in ("released_at=NULL", "released_at=now()"):
    raw_fails("append-only", UPDATE.format(change), (row.pk,))
raw_fails("append-only", "DELETE FROM django_app_goalaccountlink WHERE id=%s", (row.pk,))
raw_fails("append-only", "TRUNCATE django_app_goalaccountlink")

link(goal, main, version=3)
before = [list(model.objects.order_by("pk").values()) for model in (Goal, Account)]
call_command("migrate", "django_app", "0013", interactive=False, verbosity=0)
with connection.cursor() as c:
    c.execute("select count(*) from pg_proc where proname='ft_goal_link_append_only'"); assert c.fetchone()[0] == 0
call_command("migrate", interactive=False, verbosity=0)
assert [list(model.objects.order_by("pk").values()) for model in (Goal, Account)] == before and active() == set()
link(goal, main, version=4)
raw_fails("append-only", "DELETE FROM django_app_goalaccountlink")
''')


def test_profile_postgres_integrity_concurrency_and_migration_0015(migrated, run_pg):
    run_pg(migrated, RACE + r'''
from django.core.management import call_command
from finance_tracker.django_app.financial_profile import save_profile
from finance_tracker.django_app.models import FinancialProfile
a, b = user("a"), user("b"); account(a); account(b)
def save(income="100.00", version=0, owner=a):
    return save_profile(owner, expected_version=version, income=income, expenses="", clock=clock)
def codes(out): return sorted(getattr(r, "code", "saved") if isinstance(r, (FinancialProfile, UpdateError)) else repr(r) for r in out)

# A double click on the first save makes one row; two different first saves cannot both win.
out = race([save] * 6)
assert codes(out) == ["saved"] * 6 and [(p.owner_id, p.income_minor, p.version) for p in FinancialProfile.objects.all()] == [(a.pk, 10000, 1)], out
out = race([lambda: save("1.00", owner=b), lambda: save("2.00", owner=b)])
assert codes(out) == ["saved", "stale"] and FinancialProfile.objects.filter(owner=b).count() == 1, out
# The same for a later save, also when it repeats the saved values.
out = race([lambda: save("3.00", 1), lambda: save("4.00", 1)])
assert codes(out) == ["saved", "stale"] and FinancialProfile.objects.get(owner=a).version == 2, out
same = str(FinancialProfile.objects.get(owner=a).income_minor // 100)
out = race([lambda: save(same, 2)] * 4)
assert codes(out) == ["saved"] * 4 and FinancialProfile.objects.get(owner=a).version == 3, out
out = race([lambda: save(same, 3), lambda: save("5.00", 3)])
assert codes(out) == ["saved", "stale"] and FinancialProfile.objects.get(owner=a).version == 4, out

# A save that waits for another one sees its version afterwards, so no update is lost.
locked, go = threading.Event(), threading.Event()
def slow_save():
    with transaction.atomic():
        save("6.00", 4); locked.set(); assert go.wait(20)
holder, held = in_thread(slow_save); assert locked.wait(20)
thread, box = in_thread(lambda: save("7.00", 4)); wait_blocked(); go.set()
holder.join(20); thread.join(20); assert held["value"] is None and getattr(box["value"], "code", None) == "stale", (held, box)
assert (FinancialProfile.objects.get(owner=a).income_minor, FinancialProfile.objects.get(owner=a).version) == (600, 5)

INSERT_PROFILE = ("INSERT INTO django_app_financialprofile (owner_id, income_minor, expenses_minor, updated_at, reviewed_at, version) "
                  "VALUES (%s,%s,%s,now(),now(),%s)")
c = user("c")
raw_fails("profile_income_range", INSERT_PROFILE, (c.pk, -1, None, 1))
raw_fails("profile_expenses_range", INSERT_PROFILE, (c.pk, None, -1, 1))
raw_fails("out of range", INSERT_PROFILE, (c.pk, 2**63, None, 1))
raw_fails("profile_version_positive", INSERT_PROFILE, (c.pk, None, None, 0))
raw_fails("owner_id", INSERT_PROFILE, (a.pk, None, None, 1))

before = list(Account.objects.order_by("pk").values())
call_command("migrate", "django_app", "0014", interactive=False, verbosity=0)
assert "django_app_financialprofile" not in connection.introspection.table_names()
call_command("migrate", interactive=False, verbosity=0)
assert FinancialProfile.objects.count() == 0 and list(Account.objects.order_by("pk").values()) == before
assert save().version == 1
''')


REPORT = SNAPSHOT + r'''
from finance_tracker.django_app.goals import create_goal, set_goal_accounts
from finance_tracker.django_app.models import MonthlyReport
from finance_tracker.django_app.reports import ReportResult, generate_report
later = lambda: datetime(2027, 1, 20, 12, 0, tzinfo=timezone.utc)
DECEMBER, DECEMBER_END = date(2026, 12, 1), date(2026, 12, 31)
def make(owner, expected=0):
    return generate_report(owner, period_start=DECEMBER, expected_latest_id=expected, clock=later)
def values(owner):
    return [r.payload["wealth"]["subtotal_minor"] for r in MonthlyReport.objects.filter(owner=owner).order_by("pk")]
'''


def test_a_commit_between_two_queries_of_a_report_cannot_mix_versions(migrated, run_pg):
    run_pg(migrated, REPORT + r'''
def report_with_a_commit_inside(name, isolation):
    """Another session corrects the price of the month after the report read it for the value and before it reads the goal."""
    owner, cash, euro, eur = wealth(name)
    goal = create_goal(owner, name="Tatil", target="1000.00", target_date=date(2027, 6, 1), submission_key=uuid4(), clock=clock).goal
    set_goal_accounts(owner, goal_id=goal.pk, expected_version=1, account_ids=[cash.pk, euro.pk], clock=clock)
    capture_snapshots(owner, clock=clock); capture_snapshots(owner, clock=later)  # so that the report has no point to save
    fired, inside = [], []
    def reprice():
        latest = PriceObservation.objects.get(asset=eur).pk
        return record_price(owner, asset_id=eur.pk, expected_latest_id=latest, unit_price="46", effective_date=TODAY,
                            submission_key=uuid4(), clock=clock)
    def between(execute, sql, params, many, context):
        if sql.startswith("SET TRANSACTION"):
            inside.append(1)
            sql = sql.replace("REPEATABLE READ", isolation)
        elif 'FROM "django_app_savingsmovement"' in sql and len(inside) == 2 and not fired:  # the capture was the first one
            thread, box = in_thread(reprice)
            thread.join(30)
            fired.append(box["value"])
        return execute(sql, params, many, context)
    with connection.execute_wrapper(between):
        result = make(owner)
    assert result.created and len(fired) == 1 and not isinstance(fired[0], Exception), fired
    payload = MonthlyReport.objects.get(owner=owner).payload
    return owner, result.report.pk, (payload["wealth"]["subtotal_minor"], payload["goals"][0]["progress"]["known"])
owner, first, seen = report_with_a_commit_inside("a", "REPEATABLE READ")
assert seen == (55000, "550.00"), seen
assert make(owner, first).created and values(owner) == [55000, 56000]  # 100 + 10 x 46, and the first one is as it was
# The same steps with the default isolation save a value and a goal that never belonged together.
assert report_with_a_commit_inside("b", "READ COMMITTED")[2] == (55000, "560.00")
''')


def test_two_concurrent_reports_leave_one_revision(migrated, run_pg):
    run_pg(migrated, REPORT + r'''
owner, *_ = wealth("a")
def both(expected):
    """Both requests have looked for a newer revision and built their report before either one inserts."""
    ready, inserts = threading.Barrier(2, timeout=30), []
    def meet(execute, sql, params, many, context):
        if sql.startswith('INSERT INTO "django_app_monthlyreport"'):
            inserts.append(1)
            ready.wait()
        return execute(sql, params, many, context)
    def job():
        with connection.execute_wrapper(meet):
            return make(owner, expected)
    out = race([job, job])
    assert all(isinstance(r, ReportResult) for r in out) and len(inserts) == 2, out
    assert sorted(r.created for r in out) == [False, True] and out[0].report.pk == out[1].report.pk
    return out[0].report
first = both(0)
assert first.supersedes_id is None and MonthlyReport.objects.count() == 1
second = both(first.pk)
assert second.supersedes_id == first.pk and MonthlyReport.objects.count() == 2
# Six clicks at once, without any help with the timing.
out = race([lambda: make(owner, second.pk)] * 6)
assert sorted(r.created for r in out) == [False] * 5 + [True] and len({r.report.pk for r in out}) == 1 and MonthlyReport.objects.count() == 3, out
def nested():
    with transaction.atomic():
        make(owner)
rejects(nested, RuntimeError)
''')


def test_reports_are_append_only_same_owner_and_migration_0016_reapplies(migrated, run_pg):
    run_pg(migrated, REPORT + r'''
from django.core.management import call_command
owner, *_ = wealth("a"); other, *_ = wealth("b")
for who in (owner, other):
    capture_snapshots(who, clock=clock)
first = make(owner).report; second = make(owner, first.pk).report; theirs = make(other).report
point = WealthSnapshot.objects.get(owner=owner, as_of_date=DECEMBER_END)
assert first.wealth_snapshot_id == second.wealth_snapshot_id == point.pk
for statement in ("UPDATE django_app_monthlyreport SET id = id", "DELETE FROM django_app_monthlyreport", "TRUNCATE django_app_monthlyreport CASCADE"):
    raw_fails("append-only", statement)
COLUMNS = ("owner_id", "period_start", "period_end", "generated_at", "currency", "minor_unit_scale", "calculation_version", "wealth_snapshot_id", "supersedes_id", "payload")
def copy(source, **changes):
    return ("INSERT INTO django_app_monthlyreport (%s) SELECT %s FROM django_app_monthlyreport WHERE id=%%s" % (
        ", ".join(COLUMNS), ", ".join("%s" if name in changes else name for name in COLUMNS)),
        [changes[name] for name in COLUMNS if name in changes] + [source.pk])
raw_fails("report_one_root_per_period", *copy(first))
raw_fails("supersedes_id", *copy(second))  # the first revision has a successor already
raw_fails("report_supersedes_same_chain", *copy(first, supersedes_id=theirs.pk))
raw_fails("report_supersedes_same_chain", *copy(first, supersedes_id=second.pk, period_start=date(2026, 12, 2)))
raw_fails("report_snapshot_same_owner_and_day", *copy(first, supersedes_id=second.pk, wealth_snapshot_id=theirs.wealth_snapshot_id))
raw_fails("report_snapshot_same_owner_and_day", *copy(first, supersedes_id=second.pk, wealth_snapshot_id=WealthSnapshot.objects.get(owner=owner, as_of_date=TODAY).pk))
raw_fails("report_period_order", *copy(first, supersedes_id=second.pk, period_end=DECEMBER, wealth_snapshot_id=None))
raw_fails("report_supersedes_older", "INSERT INTO django_app_monthlyreport (id, %s) SELECT 1000, %s FROM django_app_monthlyreport WHERE id=%%s" % (
    ", ".join(COLUMNS), ", ".join("1000" if name == "supersedes_id" else name for name in COLUMNS)), [first.pk])

KEPT = (Account, BalanceObservation, HoldingObservation, PriceObservation, WealthSnapshot, SnapshotLine)
before = [list(model.objects.order_by("pk").values()) for model in KEPT]
call_command("migrate", "django_app", "0015", interactive=False, verbosity=0)
assert "django_app_monthlyreport" not in connection.introspection.table_names()
call_command("migrate", interactive=False, verbosity=0)
assert MonthlyReport.objects.count() == 0 and [list(model.objects.order_by("pk").values()) for model in KEPT] == before
assert make(owner).created; raw_fails("append-only", "DELETE FROM django_app_monthlyreport")
''')


JOBS = REPORT + r'''
from datetime import time
from finance_tracker.django_app.models import JobOccurrence, ReportSchedule
from finance_tracker.django_app.schedule import run_due_reports, save_schedule
def save(owner, day=15, version=0):
    return save_schedule(owner, expected_version=version, enabled=True, month_day=day, at=time(9), clock=clock)
'''


def test_parallel_runs_leave_one_report_and_one_occurrence(migrated, run_pg):
    run_pg(migrated, JOBS + r'''
owner, *_ = wealth("a"); save(owner)
def together(statement):
    """Both runs reach this INSERT before either one makes it."""
    ready, inserts = threading.Barrier(2, timeout=30), []
    def meet(execute, sql, params, many, context):
        if sql.startswith(f'INSERT INTO "{statement}"'):
            inserts.append(1)
            ready.wait()
        return execute(sql, params, many, context)
    def job():
        with connection.execute_wrapper(meet):
            return run_due_reports(clock=later)
    out = race([job, job])
    assert len(inserts) == 2 and out == [{"done": 1, "failed": 0, "busy": 0, "errors": 0}] * 2, out
    report, occurrence = MonthlyReport.objects.get(), JobOccurrence.objects.get()
    assert (occurrence.owner, occurrence.period_start, occurrence.status, occurrence.report_id) == (owner, DECEMBER, "done", report.pk)
together("django_app_monthlyreport")
JobOccurrence.objects.all().delete()
together("django_app_joboccurrence")
JobOccurrence.objects.all().delete()
out = race([lambda: run_due_reports(clock=later)] * 6)
assert not any(isinstance(r, Exception) or r["errors"] for r in out) and MonthlyReport.objects.count() == JobOccurrence.objects.count() == 1, out
''')


def test_schedule_and_occurrence_integrity_races_and_migration_0017(migrated, run_pg):
    run_pg(migrated, JOBS + r'''
from django.core.management import call_command
owner, *_ = wealth("a"); other, *_ = wealth("b")
def codes(out): return sorted(getattr(r, "code", "saved") if isinstance(r, (ReportSchedule, UpdateError)) else repr(r) for r in out)
out = race([lambda: save(owner)] * 6)
assert codes(out) == ["saved"] * 6 and ReportSchedule.objects.get().version == 1, out
out = race([lambda: save(owner, 16, 1), lambda: save(owner, 17, 1)])
assert codes(out) == ["saved", "stale"] and ReportSchedule.objects.get().version == 2, out
out = race([lambda: save(other, 16), lambda: save(other, 17)])
assert codes(out) == ["saved", "stale"] and ReportSchedule.objects.filter(owner=other).count() == 1, out

mine, theirs = make(owner).report, make(other).report
INSERT_JOB = "INSERT INTO django_app_joboccurrence (owner_id, kind, period_start, due_at, status, report_id, attempts, resolved_at) VALUES (%s,%s,%s,now(),%s,%s,0,now())"
raw_fails("job_report_same_owner_and_period", INSERT_JOB, (owner.pk, "report", DECEMBER, "done", theirs.pk))
raw_fails("job_report_same_owner_and_period", INSERT_JOB, (owner.pk, "report", date(2026, 11, 1), "done", mine.pk))
raw_fails("job_done_has_report", INSERT_JOB, (owner.pk, "report", DECEMBER, "done", None))
raw_fails("job_done_has_report", INSERT_JOB, (owner.pk, "report", DECEMBER, "failed", mine.pk))
raw_fails("job_done_has_report", INSERT_JOB, (owner.pk, "report", DECEMBER, "other", mine.pk))
with connection.cursor() as cursor:
    cursor.execute(INSERT_JOB, (owner.pk, "report", DECEMBER, "done", mine.pk))
raw_fails("job_once_per_period", INSERT_JOB, (owner.pk, "report", DECEMBER, "failed", None))
raw_fails("schedule_month_day_range", "UPDATE django_app_reportschedule SET month_day = 29")
raw_fails("schedule_version_positive", "UPDATE django_app_reportschedule SET version = 0")

reports = list(MonthlyReport.objects.order_by("pk").values())
call_command("migrate", "django_app", "0016", interactive=False, verbosity=0)
assert not {"django_app_reportschedule", "django_app_joboccurrence"} & set(connection.introspection.table_names())
call_command("migrate", interactive=False, verbosity=0)
assert ReportSchedule.objects.count() == JobOccurrence.objects.count() == 0 and list(MonthlyReport.objects.order_by("pk").values()) == reports
save(owner); assert run_due_reports(clock=later)["done"] == 1 and MonthlyReport.objects.count() == 2
raw_fails("job_report_same_owner_and_period", INSERT_JOB, (other.pk, "report", DECEMBER, "done", mine.pk))
''')


REMINDERS = JOBS + r'''
import sys, time as clock_time, types
from django.core.mail.backends.base import BaseEmailBackend
from django.test import override_settings
from psycopg.pq import TransactionStatus
from finance_tracker.django_app.schedule import run_due_reminders
due = lambda: datetime(2027, 1, 12, 6, 0, tzinfo=timezone.utc)  # three days before 15 January 09:00 in Istanbul
sent, states, fault = [], [], {}
def note(): states.append((connection.in_atomic_block, connection.connection.info.transaction_status))
class Backend(BaseEmailBackend):
    def open(self):
        note()
        if fault: raise fault["open"]
    def send_messages(self, messages):
        note()
        clock_time.sleep(0.3)  # the other run meets the claim meanwhile
        sent.extend(m.to for m in messages)
        return len(messages)
sys.modules["fake_mail"] = types.ModuleType("fake_mail"); sys.modules["fake_mail"].Backend = Backend
override_settings(EMAIL_BACKEND="fake_mail.Backend", REMINDER_EMAIL_FROM="x@sender.invalid", WEBAUTHN_ORIGIN="https://finance.invalid").enable()
def outcome(**changed): return {"sent": 0, "failed": 0, "uncertain": 0, "errors": 0} | changed
def verified(name):
    owner, *_ = wealth(name); save(owner)
    User.objects.filter(pk=owner.pk).update(email_verified=True); owner.refresh_from_db()
    return owner
'''


def test_parallel_runs_send_one_reminder_outside_any_transaction(migrated, run_pg):
    run_pg(migrated, REMINDERS + r'''
from django.db import transaction
owner = verified("a")
def together(prefix):
    """Both runs reach this statement before either one makes it."""
    ready, met = threading.Barrier(2, timeout=30), set()
    def meet(execute, sql, params, many, context):
        if sql.startswith(prefix) and threading.get_ident() not in met:
            met.add(threading.get_ident())
            ready.wait()
        return execute(sql, params, many, context)
    def job():
        with connection.execute_wrapper(meet):
            return run_due_reminders(clock=due)
    out = race([job, job])
    assert len(met) == 2 and outcome(sent=1) in out and outcome() in out, out
    assert sent == [[owner.email]], sent
    sent.clear()
    return JobOccurrence.objects.get()
job = together('INSERT INTO "django_app_joboccurrence"')
assert (job.owner, job.kind, job.period_start, job.status, job.attempts, job.report_id) == (owner, "reminder", DECEMBER, "sent", 1, None)
JobOccurrence.objects.all().delete()
fault["open"] = TimeoutError(); assert run_due_reminders(clock=due) == outcome(failed=1); fault.clear()
# Two retries at once: only one of them gets the second attempt.
job = together('UPDATE "django_app_joboccurrence" SET "due_at"')
assert (job.status, job.attempts) == ("sent", 2)
assert states and set(states) == {(False, TransactionStatus.IDLE)}, states
JobOccurrence.objects.all().delete()
with transaction.atomic():  # the claim could not be committed first, so nothing is sent
    assert run_due_reminders(clock=due) == outcome(errors=1)
assert not sent and not JobOccurrence.objects.exists()
''')


def test_reminder_integrity_and_migration_0018(migrated, run_pg):
    run_pg(migrated, REMINDERS + r'''
from django.core.management import call_command
owner = verified("a"); report = make(owner).report
INSERT = ("INSERT INTO django_app_joboccurrence (owner_id, kind, period_start, due_at, status, report_id, attempts, claimed_at, resolved_at) "
          "VALUES (%s,%s,%s,now(),%s,%s,%s,%s,%s)")
def add(kind, status, report_id=None, attempts=1, claimed=due(), resolved=due(), month=DECEMBER):
    return INSERT, (owner.pk, kind, month, status, report_id, attempts, claimed, resolved)
for bad in (add("reminder", "sent", report.pk), add("reminder", "done"), add("reminder", "sent", attempts=0), add("reminder", "sent", attempts=4),
            add("reminder", "sent", claimed=None), add("report", "sent", report.pk, 0, None), add("report", "sent", None, 0, None),
            add("report", "done", report.pk, 1, None), add("report", "done", report.pk, 0), add("other", "sent")):
    raw_fails("job_done_has_report", *bad)
raw_fails("job_resolved_unless_sending", *add("reminder", "sending"))
raw_fails("job_resolved_unless_sending", *add("reminder", "sent", resolved=None))
raw_fails("job_resolved_unless_sending", *add("report", "done", report.pk, 0, None, None))
with connection.cursor() as cursor:
    cursor.execute(*add("report", "done", report.pk, 0, None))
    cursor.execute(*add("reminder", "sending", resolved=None)); cursor.execute(*add("reminder", "sent", month=date(2026, 11, 1)))
raw_fails("job_once_per_period", *add("reminder", "failed"))
def rows():
    with connection.cursor() as cursor:
        cursor.execute("SELECT id, owner_id, kind, period_start, due_at, status, report_id, resolved_at FROM django_app_joboccurrence")
        return cursor.fetchall()
before = [row for row in rows() if row[2] == "report"]
call_command("migrate", "django_app", "0017", interactive=False, verbosity=0)
assert len(before) == 1 and rows() == before  # the reminder rows are gone
raw_fails("job_done_has_report", "UPDATE django_app_joboccurrence SET status = 'sent'")
raw_fails("resolved_at", "UPDATE django_app_joboccurrence SET resolved_at = NULL")
call_command("migrate", interactive=False, verbosity=0)
job = JobOccurrence.objects.get()
assert rows() == before and (job.attempts, job.claimed_at) == (0, None)
raw_fails("job_done_has_report", "UPDATE django_app_joboccurrence SET attempts = 1")
''')
