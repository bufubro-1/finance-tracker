"""TASK-042: automatic recurring flows, schedules, resolution, undo and UI (TC-076, SQLite)."""

from datetime import date, datetime, timezone

import pytest

from finance_tracker.finance_rules import recurring_due_dates


def test_recurring_due_dates_weekly_and_monthly_boundaries():
    # Weekly across month and year end: ISO weekday 4 = Thursday.
    assert recurring_due_dates(date(2026, 12, 24), date(2027, 1, 7), weekday=4) == [
        date(2026, 12, 31),
        date(2027, 1, 7),
    ]
    # after is excluded, through is included.
    assert recurring_due_dates(date(2026, 12, 20), date(2026, 12, 21), weekday=1) == [date(2026, 12, 21)]
    assert recurring_due_dates(date(2026, 12, 21), date(2026, 12, 21), weekday=1) == []

    # Monthly across 28 Feb in non-leap year (2027) and leap year (2028) and year end.
    assert recurring_due_dates(date(2026, 12, 28), date(2027, 3, 28), month_day=28) == [
        date(2027, 1, 28),
        date(2027, 2, 28),
        date(2027, 3, 28),
    ]
    assert recurring_due_dates(date(2028, 1, 28), date(2028, 3, 1), month_day=28) == [
        date(2028, 2, 28),
    ]
    assert recurring_due_dates(date(2028, 2, 28), date(2028, 3, 1), month_day=1) == [
        date(2028, 3, 1),
    ]

    # Empty ranges (after >= through).
    assert recurring_due_dates(date(2026, 12, 25), date(2026, 12, 20), weekday=5) == []
    assert recurring_due_dates(date(2026, 12, 25), date(2026, 12, 25), month_day=25) == []

    # Near date.max must not overflow.
    assert recurring_due_dates(date(9999, 12, 25), date.max, weekday=5) == [date(9999, 12, 31)]
    assert recurring_due_dates(date(9999, 12, 30), date.max, weekday=1) == []
    assert recurring_due_dates(date(9999, 12, 27), date.max, month_day=28) == [date(9999, 12, 28)]
    assert recurring_due_dates(date(9999, 12, 28), date.max, month_day=28) == []
    assert recurring_due_dates(date.max, date.max, weekday=5) == []
    assert recurring_due_dates(date.max, date.max, month_day=1) == []


@pytest.mark.parametrize("args,kwargs", [
    ((datetime(2026, 12, 1, tzinfo=timezone.utc), date(2026, 12, 31)), {"weekday": 1}),
    ((date(2026, 12, 1), datetime(2026, 12, 31, tzinfo=timezone.utc)), {"month_day": 1}),
    (("2026-12-01", date(2026, 12, 31)), {"weekday": 1}),
    ((date(2026, 12, 1), date(2026, 12, 31)), {}),
    ((date(2026, 12, 1), date(2026, 12, 31)), {"weekday": 1, "month_day": 1}),
    ((date(2026, 12, 1), date(2026, 12, 31)), {"weekday": 0}),
    ((date(2026, 12, 1), date(2026, 12, 31)), {"weekday": 8}),
    ((date(2026, 12, 1), date(2026, 12, 31)), {"weekday": True}),
    ((date(2026, 12, 1), date(2026, 12, 31)), {"month_day": 0}),
    ((date(2026, 12, 1), date(2026, 12, 31)), {"month_day": 29}),
    ((date(2026, 12, 1), date(2026, 12, 31)), {"month_day": False}),
    # Bad selectors still fail even when after >= through.
    ((date(2026, 12, 31), date(2026, 12, 1)), {"month_day": 29}),
])
def test_recurring_due_dates_rejects_bad_input(args, kwargs):
    with pytest.raises(ValueError):
        recurring_due_dates(*args, **kwargs)


SETUP = r'''
import re, secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4, uuid5
import django
django.setup()
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import OperationalError
from django.test import Client
from django.test.utils import setup_test_environment
from finance_tracker.finance_rules import local_date
from finance_tracker.django_app.models import (
    Account, BalanceObservation, HoldingObservation,
    RecurringFlow, RecurringOccurrence, SavingsMovement,
    UpdateBatch, UserSettings,
)
from finance_tracker.django_app.services import (
    RECURRING_OCCURRENCE_NAMESPACE,
    BalanceChange, UpdateError,
    account_detail_summary, account_history, account_recurring_flows,
    create_recurring_flow, create_savings_account,
    net_contributions, record_balance_update, record_money_flow,
    recorded_accounts, resolve_due_occurrences, set_account_archived,
    set_reporting_currency, stop_recurring_flow, undo_money_flow,
    update_recurring_flow,
)
setup_test_environment()
User = get_user_model()
owner = User.objects.create_user("owner@example.invalid", secrets.token_urlsafe(24))
other = User.objects.create_user("other@example.invalid", secrets.token_urlsafe(24))
BASE_TIME = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)  # Sunday 2026-12-20 in Istanbul
def at(year, month, day, hour=12, minute=0):
    return lambda: datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
def account(who=owner, name="Ana", amount="1000.00", unit="USD", when=None, **extra):
    return create_savings_account(
        who, name=name, unit=unit, opening_balance=amount,
        submission_key=uuid4(), clock=when or (lambda: BASE_TIME), **extra,
    ).account
def fresh(acc):
    return Account.objects.get(pk=acc.pk)
def rejects(fn, exc=UpdateError, code=None, text=None):
    try:
        fn()
    except exc as error:
        if code is not None:
            assert error.code == code, (error.code, str(error))
        if text is not None:
            assert text in str(error), str(error)
        return error
    raise AssertionError("expected rejection")
def counts():
    return (
        UpdateBatch.objects.count(),
        BalanceObservation.objects.count(),
        HoldingObservation.objects.count(),
        SavingsMovement.objects.count(),
        RecurringOccurrence.objects.count(),
    )
'''


def test_recurring_schedules_timezone_start_dates_and_late_opening(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Birikim", amount="1000.00", unit="USD", when=at(2026, 12, 20))
assert BalanceObservation.objects.get(account=acc).origin == "owner"

# Weekly Monday (1) with PAST start_date (2026-01-01): schedule_after = 2026-12-20, so no past dates.
w_flow = create_recurring_flow(
    owner, account_id=acc.pk, name="Haftalık katkı", direction="add", amount="100.00",
    weekday=1, month_day=None, start_date=date(2026, 1, 1), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
assert w_flow.schedule_after == date(2026, 12, 20)

# Monthly 28th with FUTURE start_date (2027-01-28): Dec 28 is skipped, Jan 28 posts.
m_flow = create_recurring_flow(
    owner, account_id=acc.pk, name="Aylık kira", direction="withdraw", amount="250.00",
    weekday=None, month_day=28, start_date=date(2027, 1, 28), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow

# Istanbul midnight boundary: 2026-12-20 20:59 UTC is 23:59 Istanbul (still Sunday Dec 20) -> nothing due.
assert recorded_accounts(owner, clock=at(2026, 12, 20, 20, 59))["accounts"][0]["minor"] == 100000
assert RecurringOccurrence.objects.count() == 0

# 2026-12-20 21:00 UTC is 00:00 Istanbul (Monday Dec 21) -> weekly Monday posts with due_date 2026-12-21.
card_mon = recorded_accounts(owner, clock=at(2026, 12, 20, 21, 0))["accounts"][0]
assert card_mon["minor"] == 110000
occ1 = RecurringOccurrence.objects.get(flow=w_flow, due_date=date(2026, 12, 21))
assert occ1.status == "posted" and occ1.posting_batch_id is not None
obs1 = BalanceObservation.objects.get(batch=occ1.posting_batch)
assert obs1.origin == "automatic" and obs1.effective_date == date(2026, 12, 21)

# Review date stays 2026-12-20, updated stays False, automatic_date is 2026-12-21.
assert card_mon["effective_date"] == date(2026, 12, 20)
assert card_mon["automatic_date"] == date(2026, 12, 21)
assert card_mon["updated"] is False
summary = account_detail_summary(owner, acc.pk, clock=at(2026, 12, 20, 21, 0))
assert summary["effective_date"] == date(2026, 12, 20)
assert summary["automatic_date"] == date(2026, 12, 21)

# Open late on 2027-02-02: Mondays Dec 28, Jan 4, Jan 11, Jan 18, Jan 25, Feb 1 (6 more) + monthly Jan 28 (1).
# Dec 28 monthly is skipped because m_flow.start_date is 2027-01-28.
# Balance: 1100 + 6*100 - 250 = 1450.00.
late_card = recorded_accounts(owner, clock=at(2027, 2, 2))["accounts"][0]
assert late_card["minor"] == 145000
assert late_card["effective_date"] == date(2026, 12, 20)
assert late_card["automatic_date"] == date(2027, 2, 1)
assert late_card["updated"] is False
assert RecurringOccurrence.objects.filter(flow=w_flow, status="posted").count() == 7
assert list(RecurringOccurrence.objects.filter(flow=m_flow).values_list("due_date", flat=True)) == [date(2027, 1, 28)]

# Second load at same clock adds nothing (exact row counts unchanged).
before = counts()
assert recorded_accounts(owner, clock=at(2027, 2, 2))["accounts"][0]["minor"] == 145000
assert counts() == before
''')


def test_recurring_same_date_inflow_before_outflow_and_manual_same_day(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Sıfır", amount="0.00", unit="USD", when=at(2026, 12, 20))
# Create withdraw flow FIRST (lower pk) and add flow SECOND (higher pk) to prove add runs before withdraw!
f_out = create_recurring_flow(
    owner, account_id=acc.pk, name="Çıkış", direction="withdraw", amount="150.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
f_in = create_recurring_flow(
    owner, account_id=acc.pk, name="Giriş", direction="add", amount="150.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
assert f_out.pk < f_in.pk

card = recorded_accounts(owner, clock=at(2026, 12, 21))["accounts"][0]
assert card["minor"] == 0
assert RecurringOccurrence.objects.get(flow=f_in, due_date=date(2026, 12, 21)).status == "posted"
assert RecurringOccurrence.objects.get(flow=f_out, due_date=date(2026, 12, 21)).status == "posted"
# Second automatic obs on same day superseded first with reason "Otomatik"; history must NOT show "Düzeltildi".
hist = account_history(owner, acc.pk, clock=at(2026, 12, 21))
assert all(row["status"] != "Düzeltildi" for row in hist)
auto_rows = [row for row in hist if row["automatic"]]
assert len(auto_rows) == 2
assert {row["flow_name"] for row in auto_rows} == {"Giriş", "Çıkış"}

# Manual Para ekle on the due date after the automatic postings: supersedes with origin="derived" and refreshes review date.
acc = fresh(acc)
manual = record_money_flow(
    owner, account_id=acc.pk, expected_version=acc.version,
    direction="add", amount="40.00", submission_key=uuid4(), clock=at(2026, 12, 21, 15, 0),
)
assert manual.observation.origin == "derived"
assert manual.observation.cash_minor == 4000
card_after = recorded_accounts(owner, clock=at(2026, 12, 21, 15, 0))["accounts"][0]
assert card_after["minor"] == 4000
assert card_after["effective_date"] == date(2026, 12, 21)
assert card_after["automatic_date"] is None
assert card_after["updated"] is True
''')


def test_recurring_all_failure_codes_not_retried_and_lock_error_retries(run_django, migrated_prototype):
    run_django(SETUP + r'''
set_reporting_currency(owner, "USD")

# 1. unknown_balance: account without observations.
legacy = Account.objects.create(
    owner=owner, name="Bilinmeyen", normalized_name="bilinmeyen",
    kind="savings", unit="USD", created_at=BASE_TIME,
)
f_unk = create_recurring_flow(
    owner, account_id=legacy.pk, name="Bilinmeyen akış", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow

# 2a. Stale version from before an automatic posting is rejected (BR-023).
acc_stale = account(name="EskiSürüm", amount="100.00", unit="USD", when=at(2026, 12, 19))
create_recurring_flow(
    owner, account_id=acc_stale.pk, name="Haftalık", direction="add", amount="25.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 19), submission_key=uuid4(),
    clock=at(2026, 12, 19),
)
# Commit a key at version 1 on Dec 20 so we can verify exact replay still works after Dec 21 posting.
replay_key = uuid4()
r_pre = record_money_flow(
    owner, account_id=acc_stale.pk, expected_version=1,
    direction="add", amount="10.00", submission_key=replay_key, clock=at(2026, 12, 20),
)
assert fresh(acc_stale).version == 2
# On Dec 21, automatic posting bumps version to 3; a new write with version 2 is stale.
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(acc_stale.pk, 2, "500.00", date(2026, 12, 21))],
    submission_key=uuid4(),
    clock=at(2026, 12, 21, 9, 0),
), code="stale")
assert fresh(acc_stale).version == 3
# Exact replay of the earlier key still replays even though version is now 3.
r_replayed = record_money_flow(
    owner, account_id=acc_stale.pk, expected_version=1,
    direction="add", amount="10.00", submission_key=replay_key, clock=at(2026, 12, 21, 9, 0),
)
assert r_replayed.created is False and r_replayed.batch.pk == r_pre.batch.pk

# 2b. owner_balance: owner balance dated on the due date (2026-12-21) fails it, while Dec 28 still posts.
acc_ob2 = account(name="SahipBakiye2", amount="100.00", unit="USD", when=at(2026, 12, 20))
f_ob2 = create_recurring_flow(
    owner, account_id=acc_ob2.pk, name="SahipTarih", direction="add", amount="25.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
# Owner records a balance dated 2026-12-21 directly (simulating an owner balance dated on the due date before resolution).
b_ob2 = UpdateBatch.objects.create(owner=owner, submission_key=uuid4(), fingerprint="1" * 64, recorded_at=datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc))
BalanceObservation.objects.create(
    owner=owner, account=acc_ob2, batch=b_ob2, cash_minor=50000,
    effective_date=date(2026, 12, 21), recorded_at=datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc), origin="owner",
)

# 3. later_record: a non-owner (derived) active observation exists after due_date 2026-12-21 (e.g. dated 2026-12-22).
acc_lr = account(name="SonrakiKayıt", amount="100.00", unit="USD", when=at(2026, 12, 20))
f_lr = create_recurring_flow(
    owner, account_id=acc_lr.pk, name="SonrakiAkış", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
b_lr = UpdateBatch.objects.create(owner=owner, submission_key=uuid4(), fingerprint="2" * 64, recorded_at=datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc))
BalanceObservation.objects.create(
    owner=owner, account=acc_lr, batch=b_lr, cash_minor=12000,
    effective_date=date(2026, 12, 22), recorded_at=datetime(2026, 12, 22, 8, 0, tzinfo=timezone.utc), origin="derived",
)

# 4. excess: withdraw above balance on Dec 21, while a second flow (add) on Dec 28 still posts!
acc_ex = account(name="Yetersiz", amount="50.00", unit="USD", when=at(2026, 12, 20))
f_ex = create_recurring_flow(
    owner, account_id=acc_ex.pk, name="BüyükÇekim", direction="withdraw", amount="80.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
f_ex_ok = create_recurring_flow(
    owner, account_id=acc_ex.pk, name="KüçükKatkı", direction="add", amount="20.00",
    weekday=2, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow

# 5. overflow: balance near MAX_MINOR + add overflows.
acc_ov = account(name="Taşma", amount="92233720368547758.07", unit="USD", when=at(2026, 12, 20))
f_ov = create_recurring_flow(
    owner, account_id=acc_ov.pk, name="TaşmaAkış", direction="add", amount="1.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow

# 6. key_conflict: unrelated batch already holds the derived uuid5 key.
acc_kc = account(name="Anahtar", amount="100.00", unit="USD", when=at(2026, 12, 20))
f_kc = create_recurring_flow(
    owner, account_id=acc_kc.pk, name="Çakışan", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
clash_key = uuid5(RECURRING_OCCURRENCE_NAMESPACE, f"{f_kc.pk}:2026-12-21")
UpdateBatch.objects.create(
    owner=owner, submission_key=clash_key, fingerprint="3" * 64,
    recorded_at=datetime(2026, 12, 20, 13, 0, tzinfo=timezone.utc),
)

# Run resolution on 2026-12-28!
resolve_due_occurrences(owner, clock=at(2026, 12, 28))

assert RecurringOccurrence.objects.get(flow=f_unk, due_date=date(2026, 12, 21)).failure_code == "unknown_balance"
assert RecurringOccurrence.objects.get(flow=f_ob2, due_date=date(2026, 12, 21)).failure_code == "owner_balance"
# Dec 28 on acc_ob2 posts on top of the 500.00 owner balance -> 525.00!
assert RecurringOccurrence.objects.get(flow=f_ob2, due_date=date(2026, 12, 28)).status == "posted"
assert RecurringOccurrence.objects.get(flow=f_lr, due_date=date(2026, 12, 21)).failure_code == "later_record"
# Dec 28 on acc_lr posts on top of 120.00 derived obs -> 130.00!
assert RecurringOccurrence.objects.get(flow=f_lr, due_date=date(2026, 12, 28)).status == "posted"
assert RecurringOccurrence.objects.get(flow=f_ex, due_date=date(2026, 12, 21)).failure_code == "excess"
# Later occurrence in the same run (Tuesday Dec 22 add 20.00) still posted!
assert RecurringOccurrence.objects.get(flow=f_ex_ok, due_date=date(2026, 12, 22)).status == "posted"
assert RecurringOccurrence.objects.get(flow=f_ov, due_date=date(2026, 12, 21)).failure_code == "overflow"
assert RecurringOccurrence.objects.get(flow=f_kc, due_date=date(2026, 12, 21)).failure_code == "key_conflict"
# Dec 28 on acc_kc has a different key and still posts!
assert RecurringOccurrence.objects.get(flow=f_kc, due_date=date(2026, 12, 28)).status == "posted"

# Re-running does not retry any failed occurrence.
before = counts()
resolve_due_occurrences(owner, clock=at(2026, 12, 28))
assert counts() == before

# SQLite lock error must NEVER be saved as failed; raises busy on write/resolver, swallowed on read, next call posts.
acc_lock = account(name="Kilit", amount="100.00", unit="USD", when=at(2026, 12, 28))
f_lock = create_recurring_flow(
    owner, account_id=acc_lock.pk, name="KilitAkış", direction="add", amount="15.00",
    weekday=2, month_day=None, start_date=date(2026, 12, 28), submission_key=uuid4(),
    clock=at(2026, 12, 28),
).flow
with patch.object(UpdateBatch.objects, "create", side_effect=OperationalError("database is locked")):
    rejects(lambda: resolve_due_occurrences(owner, clock=at(2026, 12, 29)), code="busy")
    # Read swallows busy and still returns data!
    view = recorded_accounts(owner, clock=at(2026, 12, 29))
    assert next(c for c in view["accounts"] if c["id"] == acc_lock.pk)["minor"] == 10000
assert RecurringOccurrence.objects.filter(flow=f_lock).count() == 0
# Next call succeeds and posts!
view2 = recorded_accounts(owner, clock=at(2026, 12, 29))
assert next(c for c in view2["accounts"] if c["id"] == acc_lock.pk)["minor"] == 11500
assert RecurringOccurrence.objects.get(flow=f_lock, due_date=date(2026, 12, 29)).status == "posted"
''')


def test_recurring_undo_variants_and_net_contributions(run_django, migrated_prototype):
    run_django(SETUP + r'''
# 1. Undo without later balance: removes amount, marks occurrence undone, excludes from net_contributions.
acc1 = account(name="Geri1", amount="100.00", unit="USD", when=at(2026, 12, 20))
f1 = create_recurring_flow(
    owner, account_id=acc1.pk, name="Katkı", direction="add", amount="50.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
assert net_contributions(owner, start=date(2026, 12, 20), end=date(2026, 12, 21), clock=at(2026, 12, 21)) == 5000
occ1 = RecurringOccurrence.objects.get(flow=f1, due_date=date(2026, 12, 21))
mov1 = SavingsMovement.objects.get(batch=occ1.posting_batch)
undo_key = uuid4()
u1 = undo_money_flow(
    owner, movement_id=mov1.pk, expected_version=fresh(acc1).version,
    submission_key=undo_key, clock=at(2026, 12, 22),
)
assert u1.created is True and u1.observation is not None
assert u1.observation.cash_minor == 10000 and u1.observation.origin == "derived"
occ1.refresh_from_db()
assert occ1.status == "undone" and occ1.undo_batch_id == u1.batch.pk
assert net_contributions(owner, start=date(2026, 12, 20), end=date(2026, 12, 21), clock=at(2026, 12, 22)) == 0
# Replay of undo returns same result; second distinct undo fails.
u1_replay = undo_money_flow(
    owner, movement_id=mov1.pk, expected_version=2,
    submission_key=undo_key, clock=at(2026, 12, 22),
)
assert u1_replay.created is False and u1_replay.batch.pk == u1.batch.pk and u1_replay.observation.pk == u1.observation.pk
rejects(lambda: undo_money_flow(
    owner, movement_id=mov1.pk, expected_version=fresh(acc1).version,
    submission_key=uuid4(), clock=at(2026, 12, 22),
), code="invalid")

# 2. Undo WITH a later owner balance: balance unchanged, NO observation written (observation is None), replay returns None.
acc2 = account(name="Geri2", amount="100.00", unit="USD", when=at(2026, 12, 20))
f2 = create_recurring_flow(
    owner, account_id=acc2.pk, name="Maaş", direction="add", amount="200.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
resolve_due_occurrences(owner, clock=at(2026, 12, 21))
occ2 = RecurringOccurrence.objects.get(flow=f2, due_date=date(2026, 12, 21))
mov2 = SavingsMovement.objects.get(batch=occ2.posting_batch)
# Owner records a balance of 50.00 (smaller than 200.00! proves negative check is bypassed when owner balance stands).
record_balance_update(
    owner, changes=[BalanceChange(acc2.pk, fresh(acc2).version, "50.00", date(2026, 12, 22))],
    submission_key=uuid4(), clock=at(2026, 12, 22),
)
obs_before = BalanceObservation.objects.filter(account=acc2).count()
ver_before = fresh(acc2).version
u2_key = uuid4()
u2 = undo_money_flow(
    owner, movement_id=mov2.pk, expected_version=ver_before,
    submission_key=u2_key, clock=at(2026, 12, 23),
)
assert u2.created is True and u2.observation is None
assert BalanceObservation.objects.filter(account=acc2).count() == obs_before
assert fresh(acc2).version == ver_before + 1
assert recorded_accounts(owner, clock=at(2026, 12, 23))["accounts"][1]["minor"] == 5000
occ2.refresh_from_db()
assert occ2.status == "undone" and occ2.undo_batch_id == u2.batch.pk
u2_replay = undo_money_flow(
    owner, movement_id=mov2.pk, expected_version=ver_before,
    submission_key=u2_key, clock=at(2026, 12, 23),
)
assert u2_replay.created is False and u2_replay.observation is None and u2_replay.batch.pk == u2.batch.pk

# 3. Undo WITH a later Para ekle (derived): derived does NOT count as owner-recorded -> amount removed!
acc3 = account(name="Geri3", amount="100.00", unit="USD", when=at(2026, 12, 20))
f3 = create_recurring_flow(
    owner, account_id=acc3.pk, name="Düzenli", direction="add", amount="40.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
resolve_due_occurrences(owner, clock=at(2026, 12, 21))
occ3 = RecurringOccurrence.objects.get(flow=f3, due_date=date(2026, 12, 21))
mov3 = SavingsMovement.objects.get(batch=occ3.posting_batch)
record_money_flow(
    owner, account_id=acc3.pk, expected_version=fresh(acc3).version,
    direction="add", amount="10.00", submission_key=uuid4(), clock=at(2026, 12, 22),
)
u3 = undo_money_flow(
    owner, movement_id=mov3.pk, expected_version=fresh(acc3).version,
    submission_key=uuid4(), clock=at(2026, 12, 23),
)
assert u3.observation is not None and u3.observation.cash_minor == 11000  # 100 + 40 + 10 - 40 = 110

# 4. Undo with negative result (no later owner balance): refused, occurrence stays posted!
acc4 = account(name="Geri4", amount="10.00", unit="USD", when=at(2026, 12, 20))
f4 = create_recurring_flow(
    owner, account_id=acc4.pk, name="Büyük", direction="add", amount="100.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
resolve_due_occurrences(owner, clock=at(2026, 12, 21))
occ4 = RecurringOccurrence.objects.get(flow=f4, due_date=date(2026, 12, 21))
mov4 = SavingsMovement.objects.get(batch=occ4.posting_batch)
record_money_flow(
    owner, account_id=acc4.pk, expected_version=fresh(acc4).version,
    direction="withdraw", amount="50.00", submission_key=uuid4(), clock=at(2026, 12, 22),
)
rejects(lambda: undo_money_flow(
    owner, movement_id=mov4.pk, expected_version=fresh(acc4).version,
    submission_key=uuid4(), clock=at(2026, 12, 23),
), code="invalid", text="negatif")
occ4.refresh_from_db()
assert occ4.status == "posted" and occ4.undo_batch_id is None
''')


def test_recurring_edit_stop_archive_unarchive_replay_and_units(run_django, migrated_prototype):
    run_django(SETUP + r'''
# Edit/stop/archive leave stored rows unchanged and earlier due dates post with the OLD amount first.
acc = account(name="Düzen", amount="1000.00", unit="USD", when=at(2026, 12, 20))
create_key = uuid4()
r_create = create_recurring_flow(
    owner, account_id=acc.pk, name="EskiAd", direction="add", amount="100.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=create_key,
    clock=at(2026, 12, 20),
)
assert r_create.created is True
# Double-submitted create replays one flow; different payload raises key_conflict.
r_replay = create_recurring_flow(
    owner, account_id=acc.pk, name="EskiAd", direction="add", amount="100",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=create_key,
    clock=at(2026, 12, 20),
)
assert r_replay.created is False and r_replay.flow.pk == r_create.flow.pk
assert RecurringFlow.objects.count() == 1
rejects(lambda: create_recurring_flow(
    owner, account_id=acc.pk, name="Başka", direction="add", amount="100.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=create_key,
    clock=at(2026, 12, 20),
), code="key_conflict")

# On Monday Dec 21, edit amount to 200 and change weekday to Sunday (7):
# Dec 21 MUST post first with OLD amount (100) and OLD name ("EskiAd"), and changing weekday creates NO past Sunday (Dec 20)!
edited = update_recurring_flow(
    owner, flow_id=r_create.flow.pk, expected_version=1,
    name="YeniAd", direction="add", amount="200.00",
    weekday=7, month_day=None, start_date=date(2026, 12, 1), clock=at(2026, 12, 21),
)
assert edited.version == 2 and edited.schedule_after == date(2026, 12, 21)
occ_old = RecurringOccurrence.objects.get(flow=edited, due_date=date(2026, 12, 21))
assert occ_old.name == "EskiAd" and occ_old.amount == Decimal("100") and occ_old.status == "posted"
assert RecurringOccurrence.objects.filter(flow=edited).count() == 1
# Stale replay with same target state succeeds without writing; stale with different state raises stale.
same = update_recurring_flow(
    owner, flow_id=edited.pk, expected_version=1,
    name="YeniAd", direction="add", amount="200.00",
    weekday=7, month_day=None, start_date=date(2026, 12, 1), clock=at(2026, 12, 21),
)
assert same.version == 2
rejects(lambda: update_recurring_flow(
    owner, flow_id=edited.pk, expected_version=1,
    name="Farklı", direction="add", amount="200.00",
    weekday=7, month_day=None, start_date=date(2026, 12, 1), clock=at(2026, 12, 21),
), code="stale")

# Archive on Sunday Dec 27: resolves Dec 27 (new amount 200) FIRST -> account.version bumps to 3,
# so stale archive with expected_version=2 is rejected, and version=3 archives it.
rejects(lambda: set_account_archived(
    owner, account_id=acc.pk, expected_version=2, archived=True, clock=at(2026, 12, 27),
), code="stale")
occ_27 = RecurringOccurrence.objects.get(flow=edited, due_date=date(2026, 12, 27))
assert occ_27.amount == Decimal("200") and occ_27.name == "YeniAd"
set_account_archived(owner, account_id=acc.pk, expected_version=3, archived=True, clock=at(2026, 12, 27))

# Unarchive on 2027-01-12 (after Jan 3 and Jan 10 Sundays passed while archived):
# Jan 3 and Jan 10 must be skipped; next Sunday Jan 17 posts!
set_account_archived(owner, account_id=acc.pk, expected_version=4, archived=False, clock=at(2027, 1, 12))
edited.refresh_from_db()
assert edited.schedule_after == date(2027, 1, 12) and edited.version == 3
resolve_due_occurrences(owner, clock=at(2027, 1, 12))
assert RecurringOccurrence.objects.filter(flow=edited).count() == 2
resolve_due_occurrences(owner, clock=at(2027, 1, 17))
assert list(RecurringOccurrence.objects.filter(flow=edited).order_by("due_date").values_list("due_date", flat=True)) == [
    date(2026, 12, 21), date(2026, 12, 27), date(2027, 1, 17),
]

# Stop on Sunday Jan 24: posts Jan 24 first, then stops; stopped flow cannot be edited, stop replays.
stopped = stop_recurring_flow(owner, flow_id=edited.pk, expected_version=3, clock=at(2027, 1, 24))
assert stopped.stopped_at is not None and stopped.version == 4
assert RecurringOccurrence.objects.filter(flow=edited, due_date=date(2027, 1, 24), status="posted").exists()
assert stop_recurring_flow(owner, flow_id=edited.pk, expected_version=3, clock=at(2027, 1, 24)).version == 4
rejects(lambda: update_recurring_flow(
    owner, flow_id=edited.pk, expected_version=4,
    name="Olmaz", direction="add", amount="10.00",
    weekday=7, month_day=None, start_date=date(2026, 12, 1), clock=at(2027, 1, 24),
), code="invalid")
resolve_due_occurrences(owner, clock=at(2027, 2, 1))
assert RecurringOccurrence.objects.filter(flow=edited).count() == 4

# Gold (8 decimals) and non-reporting EUR accounts.
gold = account(name="Altın", amount="1.00000001", unit="gold", when=at(2026, 12, 20))
eur = account(name="Euro", amount="50.00", unit="EUR", when=at(2026, 12, 20))
create_recurring_flow(
    owner, account_id=gold.pk, name="Gram", direction="add", amount="0.00000009",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
)
create_recurring_flow(
    owner, account_id=eur.pk, name="EuroKatkı", direction="add", amount="12.50",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
)
view = recorded_accounts(owner, clock=at(2026, 12, 21))
g_card = next(c for c in view["accounts"] if c["id"] == gold.pk)
e_card = next(c for c in view["accounts"] if c["id"] == eur.pk)
assert g_card["unit_balance"] == "1.0000001 Gram altın"
assert g_card["effective_date"] == date(2026, 12, 20) and g_card["automatic_date"] == date(2026, 12, 21)
assert g_card["updated"] is False
assert e_card["unit_balance"] == "62.5 EUR"
assert e_card["effective_date"] == date(2026, 12, 20) and e_card["automatic_date"] == date(2026, 12, 21)

# Other owner and staff refused on every recurring service.
rejects(lambda: create_recurring_flow(
    other, account_id=acc.pk, name="X", direction="add", amount="1.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
), code="not_found")
rejects(lambda: update_recurring_flow(
    other, flow_id=edited.pk, expected_version=4, name="X", direction="add", amount="1.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), clock=at(2026, 12, 20),
), code="not_found")
rejects(lambda: stop_recurring_flow(other, flow_id=edited.pk, expected_version=4), code="not_found")
rejects(lambda: account_recurring_flows(other, acc.pk), code="not_found")
staff = User.objects.create_user("staff@example.invalid", secrets.token_urlsafe(24), is_staff=True)
rejects(lambda: resolve_due_occurrences(staff), exc=PermissionDenied)
rejects(lambda: account_recurring_flows(staff, acc.pk), exc=PermissionDenied)
''')


WEB = SETUP + r'''
NOW = datetime.now(timezone.utc)
TODAY = local_date(NOW, "Europe/Istanbul")
YESTERDAY = TODAY - timedelta(days=1)
client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
client.force_login(owner)
def detail_path(acc):
    return f"/accounts/{acc.pk}/"
def flow_add_path(acc):
    return f"/accounts/{acc.pk}/akis/ekle/"
def flow_edit_path(acc, flow):
    return f"/accounts/{acc.pk}/akis/{flow.pk}/"
def flow_stop_path(acc, flow):
    return f"/accounts/{acc.pk}/akis/{flow.pk}/durdur/"
def undo_path(acc):
    return f"/accounts/{acc.pk}/geri-al/"
def csrf_from(path):
    response = client.get(path)
    assert response.status_code == 200, (path, response.status_code)
    html = response.content.decode()
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)[1]
    return token, html, response
'''


def test_web_recurring_create_edit_stop_undo_escaping_and_access(run_django, migrated_prototype):
    run_django(WEB + r'''
t_open = NOW - timedelta(days=10)
acc = account(name="Ana", amount="100.00", unit="USD", when=lambda: t_open)
acc2 = account(name="İkinci", amount="50.00", unit="USD", when=lambda: t_open)
other_acc = account(other, name="Başka", amount="50.00", unit="USD", when=lambda: t_open)

# Account detail has Tekrarlayan akışlar section and Akış ekle link.
_, html, _ = csrf_from(detail_path(acc))
assert "Tekrarlayan akışlar" in html
assert f'href="{flow_add_path(acc)}"' in html

# Create form has Haftalık / Aylık optgroups, initial today date, help text.
tok, form_html, _ = csrf_from(flow_add_path(acc))
assert 'label="Haftalık"' in form_html and 'label="Aylık"' in form_html
assert f'value="{TODAY.isoformat()}"' in form_html
assert "otomatik" in form_html.lower()
sub_key = re.search(r'name="submission_key" value="([^"]+)"', form_html)[1]

# Invalid amount preserves valid input (name, schedule, start_date).
bad = client.post(flow_add_path(acc), {
    "csrfmiddlewaretoken": tok,
    "name": "Maaş<script>x</script>",
    "direction": "add",
    "amount": "0",
    "schedule": f"w{TODAY.isoweekday()}",
    "start_date": TODAY.isoformat(),
    "submission_key": sub_key,
})
assert bad.status_code == 200
bad_html = bad.content.decode()
assert "Maaş&lt;script&gt;x&lt;/script&gt;" in bad_html
assert "<script>x</script>" not in bad_html

# Valid create redirects to account detail and escapes flow name.
res = client.post(flow_add_path(acc), {
    "csrfmiddlewaretoken": tok,
    "name": "Maaş<script>x</script>",
    "direction": "add",
    "amount": "25.00",
    "schedule": f"w{TODAY.isoweekday()}",
    "start_date": TODAY.isoformat(),
    "submission_key": sub_key,
})
assert res.status_code == 302
flow = RecurringFlow.objects.get(owner=owner, account=acc)
assert flow.name == "Maaş<script>x</script>"

# Simulate a past schedule_after so the flow posts on TODAY, plus a second flow that fails with excess.
RecurringFlow.objects.filter(pk=flow.pk).update(schedule_after=TODAY - timedelta(days=7), start_date=TODAY - timedelta(days=7))
f_fail = create_recurring_flow(
    owner, account_id=acc.pk, name="Fazla<script>f</script>", direction="withdraw", amount="500.00",
    weekday=TODAY.isoweekday(), month_day=None, start_date=TODAY, submission_key=uuid4(),
    clock=lambda: NOW,
).flow
RecurringFlow.objects.filter(pk=f_fail.pk).update(schedule_after=TODAY - timedelta(days=7), start_date=TODAY - timedelta(days=7))

# Loading account_detail resolves both (one posted, one failed), still returns 200, shows badge, escaped names, and İşlenemeyenler.
tok_d, detail_html, _ = csrf_from(detail_path(acc))
assert "Maaş&lt;script&gt;x&lt;/script&gt;" in detail_html
assert "Fazla&lt;script&gt;f&lt;/script&gt;" in detail_html
assert "<script>x</script>" not in detail_html and "<script>f</script>" not in detail_html
assert "otomatik" in detail_html
assert "İşlenemeyenler" in detail_html
assert "Bakiye yetersiz" in detail_html

# Accounts card shows review date (opening date) AND " · otomatik işlem <TODAY>"!
accounts_res = client.get("/accounts/")
assert accounts_res.status_code == 200
accounts_html = accounts_res.content.decode()
open_day = local_date(t_open, "Europe/Istanbul").isoformat()
assert open_day in accounts_html
assert f"· otomatik işlem {TODAY.isoformat()}" in accounts_html

# Undo the automatic entry from account_detail via POST undo_money_flow.
occ_posted = RecurringOccurrence.objects.get(flow=flow, status="posted")
mov_posted = SavingsMovement.objects.get(batch=occ_posted.posting_batch)
undo_res = client.post(undo_path(acc), {
    "csrfmiddlewaretoken": tok_d,
    "movement_id": str(mov_posted.pk),
    "expected_version": str(fresh(acc).version),
    "submission_key": str(uuid4()),
})
assert undo_res.status_code == 302
occ_posted.refresh_from_db()
assert occ_posted.status == "undone"

# Edit flow via web, including stale version reopen link.
tok_e, edit_html, _ = csrf_from(flow_edit_path(acc, flow))
assert "Maaş&lt;script&gt;x&lt;/script&gt;" in edit_html
edit_ok = client.post(flow_edit_path(acc, flow), {
    "csrfmiddlewaretoken": tok_e,
    "name": "GüncelMaaş",
    "direction": "add",
    "amount": "30.00",
    "schedule": "m15",
    "start_date": TODAY.isoformat(),
    "expected_version": str(flow.version),
})
assert edit_ok.status_code == 302
flow.refresh_from_db()
assert flow.name == "GüncelMaaş" and flow.month_day == 15 and flow.version == 2

# Stale edit with version 1 offers reopen link.
edit_stale = client.post(flow_edit_path(acc, flow), {
    "csrfmiddlewaretoken": tok_e,
    "name": "EskiDeneme",
    "direction": "add",
    "amount": "35.00",
    "schedule": "m15",
    "start_date": TODAY.isoformat(),
    "expected_version": "1",
})
assert edit_stale.status_code == 200
stale_html = edit_stale.content.decode()
assert "değişti" in stale_html
assert f'href="{flow_edit_path(acc, flow)}"' in stale_html

# Stop flow via POST.
tok_s, _, _ = csrf_from(detail_path(acc))
stop_res = client.post(flow_stop_path(acc, flow), {
    "csrfmiddlewaretoken": tok_s,
    "expected_version": str(flow.version),
})
assert stop_res.status_code == 302
flow.refresh_from_db()
assert flow.stopped_at is not None

# Archived account shows Tekrarlayan akışlar read-only (no Akış ekle / Düzenle / Durdur links).
set_account_archived(owner, account_id=acc.pk, expected_version=fresh(acc).version, archived=True, clock=lambda: NOW)
_, arch_html, _ = csrf_from(detail_path(acc))
assert "Tekrarlayan akışlar" in arch_html
assert "GüncelMaaş" in arch_html
assert flow_add_path(acc) not in arch_html
assert flow_stop_path(acc, f_fail) not in arch_html

# Flow belonging to another account of the SAME owner -> 404.
assert client.get(flow_edit_path(acc2, flow)).status_code == 404
assert client.post(flow_stop_path(acc2, flow), {"csrfmiddlewaretoken": tok_s, "expected_version": "1"}).status_code == 404

# Foreign owner -> 404 on every new URL.
other_client = Client(HTTP_HOST="127.0.0.1")
other_client.force_login(other)
assert other_client.get(flow_add_path(acc)).status_code == 404
assert other_client.post(flow_add_path(acc), {}).status_code == 404
assert other_client.get(flow_edit_path(acc, flow)).status_code == 404
assert other_client.post(flow_edit_path(acc, flow), {}).status_code == 404
assert other_client.post(flow_stop_path(acc, flow), {}).status_code == 404

# Staff -> 403 on every new URL.
staff = User.objects.create_user("admin-rec@example.invalid", secrets.token_urlsafe(24), is_staff=True)
sc = Client(HTTP_HOST="127.0.0.1")
sc.force_login(staff)
assert sc.get(flow_add_path(acc)).status_code == 403
assert sc.post(flow_add_path(acc), {}).status_code == 403
assert sc.get(flow_edit_path(acc, flow)).status_code == 403
assert sc.post(flow_edit_path(acc, flow), {}).status_code == 403
assert sc.post(flow_stop_path(acc, flow), {}).status_code == 403
''')


def test_recurring_edge_cases_review_date_supersede_busy_write_and_ordering(run_django, migrated_prototype):
    run_django(SETUP + r'''
# 1. Superseded non-automatic same-day row keeps its review date when an automatic row supersedes it.
acc = account(name="ÜstÜste", amount="100.00", unit="USD", when=at(2026, 12, 20))
f_auto = create_recurring_flow(
    owner, account_id=acc.pk, name="Oto", direction="add", amount="20.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
# Insert a same-day derived row on 2026-12-21 before resolver runs.
b_der = UpdateBatch.objects.create(
    owner=owner, submission_key=uuid4(), fingerprint="4" * 64,
    recorded_at=datetime(2026, 12, 21, 7, 0, tzinfo=timezone.utc),
)
der_obs = BalanceObservation.objects.create(
    owner=owner, account=acc, batch=b_der, cash_minor=15000,
    effective_date=date(2026, 12, 21), recorded_at=datetime(2026, 12, 21, 7, 0, tzinfo=timezone.utc),
    origin="derived",
)
resolve_due_occurrences(owner, clock=at(2026, 12, 21, 12, 0))
occ = RecurringOccurrence.objects.get(flow=f_auto, due_date=date(2026, 12, 21))
assert occ.status == "posted"
auto_obs = BalanceObservation.objects.get(batch=occ.posting_batch)
assert auto_obs.supersedes_id == der_obs.pk and auto_obs.reason == "Otomatik" and auto_obs.cash_minor == 17000
# Even though der_obs is superseded by auto_obs, review date is 2026-12-21 (from der_obs)!
card = recorded_accounts(owner, clock=at(2026, 12, 21, 12, 0))["accounts"][0]
assert card["effective_date"] == date(2026, 12, 21)
assert card["automatic_date"] == date(2026, 12, 21)
assert card["updated"] is True

# 2. Write functions propagate busy when resolver hits a SQLite lock error.
f_next = create_recurring_flow(
    owner, account_id=acc.pk, name="Salı", direction="add", amount="5.00",
    weekday=2, month_day=None, start_date=date(2026, 12, 21), submission_key=uuid4(),
    clock=at(2026, 12, 21),
).flow
with patch.object(UpdateBatch.objects, "create", side_effect=OperationalError("database is locked")):
    rejects(lambda: record_money_flow(
        owner, account_id=acc.pk, expected_version=fresh(acc).version,
        direction="add", amount="1.00", submission_key=uuid4(), clock=at(2026, 12, 22),
    ), code="busy")
assert RecurringOccurrence.objects.filter(flow=f_next).count() == 0

# 3. account_recurring_flows lists active flows first, then stopped ones, and failed newest first.
stop_recurring_flow(owner, flow_id=f_auto.pk, expected_version=1, clock=at(2026, 12, 22))
info = account_recurring_flows(owner, acc.pk, clock=at(2026, 12, 22))
assert [item["id"] for item in info["flows"]] == [f_next.pk, f_auto.pk]
assert info["flows"][0]["is_stopped"] is False and info["flows"][0]["next_due_date"] == date(2026, 12, 29)
assert info["flows"][1]["is_stopped"] is True and info["flows"][1]["next_due_date"] is None

# 4. Gold account undo with later owner holding observation leaves balance unchanged and writes no observation.
gold = account(name="AltınGeri", amount="2.0", unit="gold", when=at(2026, 12, 20))
f_gold = create_recurring_flow(
    owner, account_id=gold.pk, name="GramOto", direction="add", amount="0.5",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
resolve_due_occurrences(owner, clock=at(2026, 12, 21))
occ_g = RecurringOccurrence.objects.get(flow=f_gold, due_date=date(2026, 12, 21))
mov_g = SavingsMovement.objects.get(batch=occ_g.posting_batch)
gold_asset = HoldingObservation.objects.filter(account=gold).first().asset
from finance_tracker.django_app.services import HoldingChange
record_balance_update(
    owner,
    changes=[BalanceChange(gold.pk, fresh(gold).version, None, date(2026, 12, 22),
                           holdings=(HoldingChange(gold_asset.pk, "0.1"),))],
    submission_key=uuid4(),
    clock=at(2026, 12, 22),
)
before_h = HoldingObservation.objects.filter(account=gold).count()
u_g = undo_money_flow(
    owner, movement_id=mov_g.pk, expected_version=fresh(gold).version,
    submission_key=uuid4(), clock=at(2026, 12, 23),
)
assert u_g.observation is None and HoldingObservation.objects.filter(account=gold).count() == before_h
occ_g.refresh_from_db()
assert occ_g.status == "undone" and occ_g.undo_batch_id == u_g.batch.pk
''')


def test_flow_observation_error_order_regression(run_django, migrated_prototype):
    run_django(SETUP + r'''
set_reporting_currency(owner, "USD")

# 1. Account whose ONLY observation is in the future: record_money_flow must report later record, not unknown.
future_only = Account.objects.create(
    owner=owner, name="GelecekTek", normalized_name="gelecektek",
    kind="savings", unit="USD", created_at=BASE_TIME,
)
b_fut = UpdateBatch.objects.create(
    owner=owner, submission_key=uuid4(), fingerprint="5" * 64, recorded_at=BASE_TIME,
)
BalanceObservation.objects.create(
    owner=owner, account=future_only, batch=b_fut, cash_minor=5000,
    effective_date=date(2026, 12, 25), recorded_at=BASE_TIME, origin="owner",
)
rejects(lambda: record_money_flow(
    owner, account_id=future_only.pk, expected_version=1,
    direction="add", amount="10.00", submission_key=uuid4(), clock=at(2026, 12, 20),
), code="invalid", text="sonraki bir tarihe ait kayıt")

# 2. Automatic posting on future_only (only observation is a future owner observation):
# owner_balance must come before later_record and unknown_balance.
f_fut_owner = create_recurring_flow(
    owner, account_id=future_only.pk, name="GelecekSahip", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
resolve_due_occurrences(owner, clock=at(2026, 12, 21))
assert RecurringOccurrence.objects.get(flow=f_fut_owner, due_date=date(2026, 12, 21)).failure_code == "owner_balance"

# 3. Account whose only observation is a future DERIVED observation:
# automatic posting reports later_record (not unknown_balance).
future_derived = Account.objects.create(
    owner=owner, name="GelecekTüretilmiş", normalized_name="gelecektüretilmiş",
    kind="savings", unit="USD", created_at=BASE_TIME,
)
b_fder = UpdateBatch.objects.create(
    owner=owner, submission_key=uuid4(), fingerprint="6" * 64, recorded_at=BASE_TIME,
)
BalanceObservation.objects.create(
    owner=owner, account=future_derived, batch=b_fder, cash_minor=5000,
    effective_date=date(2026, 12, 25), recorded_at=BASE_TIME, origin="derived",
)
f_fut_der = create_recurring_flow(
    owner, account_id=future_derived.pk, name="GelecekTüret", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
resolve_due_occurrences(owner, clock=at(2026, 12, 21))
assert RecurringOccurrence.objects.get(flow=f_fut_der, due_date=date(2026, 12, 21)).failure_code == "later_record"

# 4. Unsupported currency comes BEFORE later_record.
UserSettings.objects.filter(owner=owner).delete()
rejects(lambda: record_money_flow(
    owner, account_id=future_only.pk, expected_version=1,
    direction="add", amount="10.00", submission_key=uuid4(), clock=at(2026, 12, 20),
), code="invalid", text="bilinmiyor")
''')


def test_undo_money_flow_resolves_due_occurrences_before_version_check(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="GeriÇöz", amount="100.00", unit="USD", when=at(2026, 12, 20))
manual = record_money_flow(
    owner, account_id=acc.pk, expected_version=fresh(acc).version,
    direction="add", amount="25.00", submission_key=uuid4(), clock=at(2026, 12, 20, 14, 0),
)
flow = create_recurring_flow(
    owner, account_id=acc.pk, name="Pazartesi", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20, 15, 0),
).flow
version_before = fresh(acc).version
assert RecurringOccurrence.objects.filter(flow=flow).count() == 0

# Call undo_money_flow past the due date with the version read before; resolution runs first and moves version.
rejects(lambda: undo_money_flow(
    owner, movement_id=manual.movement.pk, expected_version=version_before,
    submission_key=uuid4(), clock=at(2026, 12, 21, 12, 0),
), code="stale")

occ = RecurringOccurrence.objects.get(flow=flow, due_date=date(2026, 12, 21))
assert occ.status == "posted" and occ.posting_batch_id is not None
assert fresh(acc).version == version_before + 1
manual.movement.refresh_from_db()
assert manual.movement.withdrawn_at is None
''')


def test_undo_automatic_occurrence_ignores_owner_balance_dated_before_due_date(run_django, migrated_prototype):
    run_django(SETUP + r'''
from finance_tracker.django_app.services import HoldingChange

# 1. Reporting-currency (BalanceObservation) branch.
acc_usd = account(name="GeçmişBakiyeUSD", amount="100.00", unit="USD", when=at(2026, 12, 18))
f_usd = create_recurring_flow(
    owner, account_id=acc_usd.pk, name="OtoUSD", direction="add", amount="50.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 18), submission_key=uuid4(),
    clock=at(2026, 12, 18),
).flow
resolve_due_occurrences(owner, clock=at(2026, 12, 21, 12, 0))
occ_usd = RecurringOccurrence.objects.get(flow=f_usd, due_date=date(2026, 12, 21))
mov_usd = SavingsMovement.objects.get(batch=occ_usd.posting_batch)

# After D (2026-12-21), record an owner balance whose effective_date is BEFORE D (2026-12-20).
record_balance_update(
    owner,
    changes=[BalanceChange(acc_usd.pk, fresh(acc_usd).version, "120.00", date(2026, 12, 20))],
    submission_key=uuid4(),
    clock=at(2026, 12, 22, 12, 0),
)
u_usd = undo_money_flow(
    owner, movement_id=mov_usd.pk, expected_version=fresh(acc_usd).version,
    submission_key=uuid4(), clock=at(2026, 12, 23, 12, 0),
)
assert isinstance(u_usd.observation, BalanceObservation)
assert u_usd.observation.origin == "derived" and u_usd.observation.reason == "Geri al"
assert u_usd.observation.cash_minor == 10000
occ_usd.refresh_from_db()
assert occ_usd.status == "undone" and occ_usd.undo_batch_id == u_usd.batch.pk
usd_card = next(c for c in recorded_accounts(owner, clock=at(2026, 12, 23, 12, 0))["accounts"] if c["id"] == acc_usd.pk)
assert usd_card["minor"] == 10000

# 2. Holding (HoldingObservation) branch.
acc_gold = account(name="GeçmişBakiyeAltın", amount="2.0", unit="gold", when=at(2026, 12, 18))
f_gold = create_recurring_flow(
    owner, account_id=acc_gold.pk, name="OtoAltın", direction="add", amount="0.5",
    weekday=1, month_day=None, start_date=date(2026, 12, 18), submission_key=uuid4(),
    clock=at(2026, 12, 18),
).flow
resolve_due_occurrences(owner, clock=at(2026, 12, 21, 12, 0))
occ_gold = RecurringOccurrence.objects.get(flow=f_gold, due_date=date(2026, 12, 21))
mov_gold = SavingsMovement.objects.get(batch=occ_gold.posting_batch)
gold_asset = HoldingObservation.objects.filter(account=acc_gold).first().asset

# After D (2026-12-21), record an owner holding balance whose effective_date is BEFORE D (2026-12-20).
record_balance_update(
    owner,
    changes=[BalanceChange(acc_gold.pk, fresh(acc_gold).version, None, date(2026, 12, 20),
                           holdings=(HoldingChange(gold_asset.pk, "2.2"),))],
    submission_key=uuid4(),
    clock=at(2026, 12, 22, 12, 0),
)
u_gold = undo_money_flow(
    owner, movement_id=mov_gold.pk, expected_version=fresh(acc_gold).version,
    submission_key=uuid4(), clock=at(2026, 12, 23, 12, 0),
)
assert isinstance(u_gold.observation, HoldingObservation)
assert u_gold.observation.origin == "derived" and u_gold.observation.reason == "Geri al"
assert u_gold.observation.quantity == Decimal("2")
occ_gold.refresh_from_db()
assert occ_gold.status == "undone" and occ_gold.undo_batch_id == u_gold.batch.pk
gold_card = next(c for c in recorded_accounts(owner, clock=at(2026, 12, 23, 12, 0))["accounts"] if c["id"] == acc_gold.pk)
assert gold_card["unit_balance"] == "2 Gram altın"
''')


def test_account_history_resolves_due_occurrences_on_first_read(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="İlkGeçmiş", amount="100.00", unit="USD", when=at(2026, 12, 20))
flow = create_recurring_flow(
    owner, account_id=acc.pk, name="İlkOkuma", direction="add", amount="35.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(),
    clock=at(2026, 12, 20),
).flow
assert RecurringOccurrence.objects.filter(flow=flow).count() == 0

# Call account_history directly as the FIRST read past the due date.
hist = account_history(owner, acc.pk, clock=at(2026, 12, 21, 12, 0))

occ = RecurringOccurrence.objects.get(flow=flow, due_date=date(2026, 12, 21))
assert occ.status == "posted"
auto_rows = [row for row in hist if row["automatic"]]
assert len(auto_rows) == 1
assert auto_rows[0]["flow_name"] == "İlkOkuma"
assert auto_rows[0]["effective_date"] == date(2026, 12, 21)
assert auto_rows[0]["movement"]["amount"] == "35.00"
''')


def test_recurring_stop_stale_and_archived_account_guards(run_django, migrated_prototype):
    run_django(WEB + r'''
acc = account(name="DurdurArşiv", amount="200.00", unit="USD", when=lambda: NOW - timedelta(days=1))
flow = create_recurring_flow(
    owner, account_id=acc.pk, name="Düzenli", direction="add", amount="20.00",
    weekday=None, month_day=28, start_date=TODAY + timedelta(days=30),
    submission_key=uuid4(), clock=lambda: NOW,
).flow
# Advance version to 2 while keeping the flow active.
flow = update_recurring_flow(
    owner, flow_id=flow.pk, expected_version=1, name="DüzenliV2", direction="add", amount="25.00",
    weekday=None, month_day=28, start_date=TODAY + timedelta(days=30), clock=lambda: NOW,
)
assert flow.version == 2 and flow.stopped_at is None

# 1a. Service: stale expected_version on an ACTIVE flow raises stale and leaves flow active.
rejects(lambda: stop_recurring_flow(
    owner, flow_id=flow.pk, expected_version=1, clock=lambda: NOW,
), code="stale")
flow.refresh_from_db()
assert flow.stopped_at is None and flow.version == 2

# 1b. Web POST: stale expected_version on an ACTIVE flow renders 200 with stale error + reopen link, leaves flow active.
tok, _, _ = csrf_from(detail_path(acc))
stale_res = client.post(flow_stop_path(acc, flow), {
    "csrfmiddlewaretoken": tok,
    "expected_version": "1",
})
assert stale_res.status_code == 200
stale_html = stale_res.content.decode()
assert "değişti" in stale_html
assert f'href="{detail_path(acc)}"' in stale_html
assert "Formu güncel bilgilerle yeniden aç" in stale_html
flow.refresh_from_db()
assert flow.stopped_at is None and flow.version == 2

# 2. Archived account: create, update, and stop all raise UpdateError("archived") and write nothing.
set_account_archived(owner, account_id=acc.pk, expected_version=fresh(acc).version, archived=True, clock=lambda: NOW)
before_counts = counts()
before_flow_count = RecurringFlow.objects.count()
before_acc_ver = fresh(acc).version
before_flow_state = (flow.name, flow.amount, flow.version, flow.stopped_at)

rejects(lambda: create_recurring_flow(
    owner, account_id=acc.pk, name="Yeni", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=TODAY, submission_key=uuid4(), clock=lambda: NOW,
), code="archived")
rejects(lambda: update_recurring_flow(
    owner, flow_id=flow.pk, expected_version=flow.version, name="Değiş", direction="add", amount="30.00",
    weekday=2, month_day=None, start_date=TODAY, clock=lambda: NOW,
), code="archived")
rejects(lambda: stop_recurring_flow(
    owner, flow_id=flow.pk, expected_version=flow.version, clock=lambda: NOW,
), code="archived")

flow.refresh_from_db()
assert counts() == before_counts
assert RecurringFlow.objects.count() == before_flow_count
assert fresh(acc).version == before_acc_ver
assert (flow.name, flow.amount, flow.version, flow.stopped_at) == before_flow_state
''')


def test_recurring_non_reporting_summary_and_failure_codes(run_django, migrated_prototype):
    run_django(SETUP + r'''
# 4. account_detail_summary on gold and EUR after automatic posting: effective_date stays owner's, automatic_date is due date.
gold = account(name="AltınÖzet", amount="1.00000001", unit="gold", when=at(2026, 12, 20))
eur = account(name="EuroÖzet", amount="50.00", unit="EUR", when=at(2026, 12, 20))
create_recurring_flow(
    owner, account_id=gold.pk, name="GramOto", direction="add", amount="0.00000009",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=at(2026, 12, 20),
)
create_recurring_flow(
    owner, account_id=eur.pk, name="EuroOto", direction="add", amount="12.50",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=at(2026, 12, 20),
)
gold_summary = account_detail_summary(owner, gold.pk, clock=at(2026, 12, 21))
eur_summary = account_detail_summary(owner, eur.pk, clock=at(2026, 12, 21))
assert gold_summary["unit_balance"] == "1.0000001 Gram altın"
assert gold_summary["effective_date"] == date(2026, 12, 20)
assert gold_summary["automatic_date"] == date(2026, 12, 21)
assert eur_summary["unit_balance"] == "62.5 EUR"
assert eur_summary["effective_date"] == date(2026, 12, 20)
assert eur_summary["automatic_date"] == date(2026, 12, 21)

# 5. Non-reporting automatic postings: excess withdrawal and overflow fail without changing quantity.
eur_ex = account(name="EuroYetersiz", amount="20.00", unit="EUR", when=at(2026, 12, 20))
gold_ex = account(name="AltınYetersiz", amount="1.5", unit="gold", when=at(2026, 12, 20))
eur_ov = account(name="EuroTaşma", amount="92233720368547758.07", unit="EUR", when=at(2026, 12, 20))
gold_ov = account(name="AltınTaşma", amount="999999999999999999999999999999.99999999", unit="gold", when=at(2026, 12, 20))

f_eur_ex = create_recurring_flow(
    owner, account_id=eur_ex.pk, name="EurÇek", direction="withdraw", amount="25.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=at(2026, 12, 20),
).flow
f_gold_ex = create_recurring_flow(
    owner, account_id=gold_ex.pk, name="AltınÇek", direction="withdraw", amount="2.0",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=at(2026, 12, 20),
).flow
f_eur_ov = create_recurring_flow(
    owner, account_id=eur_ov.pk, name="EurTaş", direction="add", amount="0.01",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=at(2026, 12, 20),
).flow
f_gold_ov = create_recurring_flow(
    owner, account_id=gold_ov.pk, name="AltınTaş", direction="add", amount="0.00000001",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=at(2026, 12, 20),
).flow

resolve_due_occurrences(owner, clock=at(2026, 12, 21))

for acc_item, flow_item, expected_code, expected_qty in (
    (eur_ex, f_eur_ex, "excess", Decimal("20")),
    (gold_ex, f_gold_ex, "excess", Decimal("1.5")),
    (eur_ov, f_eur_ov, "overflow", Decimal("92233720368547758.07")),
    (gold_ov, f_gold_ov, "overflow", Decimal("999999999999999999999999999999.99999999")),
):
    occ = RecurringOccurrence.objects.get(flow=flow_item, due_date=date(2026, 12, 21))
    assert occ.status == "failed" and occ.failure_code == expected_code and occ.posting_batch_id is None
    assert HoldingObservation.objects.filter(account=acc_item).count() == 1
    assert HoldingObservation.objects.get(account=acc_item).quantity == expected_qty
''')


def test_account_recurring_flows_ordering_stopped_and_failed(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Sıra", amount="10.00", unit="USD", when=at(2026, 12, 20))
f_fail = create_recurring_flow(
    owner, account_id=acc.pk, name="Başarısız", direction="withdraw", amount="50.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20), submission_key=uuid4(), clock=at(2026, 12, 20),
).flow
f_s1 = create_recurring_flow(
    owner, account_id=acc.pk, name="Dur1", direction="add", amount="5.00",
    weekday=None, month_day=15, start_date=date(2027, 6, 1), submission_key=uuid4(), clock=at(2026, 12, 20),
).flow
f_s2 = create_recurring_flow(
    owner, account_id=acc.pk, name="Dur2", direction="add", amount="5.00",
    weekday=None, month_day=15, start_date=date(2027, 6, 1), submission_key=uuid4(), clock=at(2026, 12, 20),
).flow
f_s3 = create_recurring_flow(
    owner, account_id=acc.pk, name="Dur3", direction="add", amount="5.00",
    weekday=None, month_day=15, start_date=date(2027, 6, 1), submission_key=uuid4(), clock=at(2026, 12, 20),
).flow
f_active = create_recurring_flow(
    owner, account_id=acc.pk, name="AktifSon", direction="add", amount="5.00",
    weekday=None, month_day=15, start_date=date(2027, 6, 1), submission_key=uuid4(), clock=at(2026, 12, 20),
).flow

# Stop f_s1 at Dec 22, f_s2 at Dec 23 (newest), f_s3 at Dec 22 (same time as f_s1, higher pk).
stop_recurring_flow(owner, flow_id=f_s1.pk, expected_version=1, clock=at(2026, 12, 22, 10, 0))
stop_recurring_flow(owner, flow_id=f_s2.pk, expected_version=1, clock=at(2026, 12, 23, 10, 0))
stop_recurring_flow(owner, flow_id=f_s3.pk, expected_version=1, clock=at(2026, 12, 22, 10, 0))

# Resolving on Dec 28 creates two failed occurrences for f_fail (Dec 21 and Dec 28).
info = account_recurring_flows(owner, acc.pk, clock=at(2026, 12, 28, 12, 0))
assert [item["id"] for item in info["flows"]] == [f_fail.pk, f_active.pk, f_s2.pk, f_s3.pk, f_s1.pk]
assert [item["due_date"] for item in info["failed"]] == [date(2026, 12, 28), date(2026, 12, 21)]
''')


def test_recurring_name_validation_stopped_edit_and_stop_method(run_django, migrated_prototype):
    run_django(WEB + r'''
from finance_tracker.django_app.forms import RecurringFlowForm

acc = account(name="AdVeDurum", amount="100.00", unit="USD", when=lambda: NOW - timedelta(days=1))
flow = create_recurring_flow(
    owner, account_id=acc.pk, name="Başlangıç", direction="add", amount="10.00",
    weekday=None, month_day=28, start_date=TODAY + timedelta(days=30),
    submission_key=uuid4(), clock=lambda: NOW,
).flow

# 7a. Flow name with control char, 101 chars, or only spaces: refused by service and form.
for bad_name in ("Maaş\x07Adı", "a" * 101, "   "):
    rejects(lambda name=bad_name: create_recurring_flow(
        owner, account_id=acc.pk, name=name, direction="add", amount="10.00",
        weekday=1, month_day=None, start_date=TODAY, submission_key=uuid4(), clock=lambda: NOW,
    ), code="invalid")
    rejects(lambda name=bad_name: update_recurring_flow(
        owner, flow_id=flow.pk, expected_version=flow.version, name=name, direction="add", amount="10.00",
        weekday=1, month_day=None, start_date=TODAY, clock=lambda: NOW,
    ), code="invalid")
    form = RecurringFlowForm({
        "name": bad_name,
        "direction": "add",
        "amount": "10.00",
        "schedule": "w1",
        "start_date": TODAY.isoformat(),
        "submission_key": str(uuid4()),
    }, unit="USD", mode="create")
    assert not form.is_valid() and "name" in form.errors, (bad_name, form.errors)
assert RecurringFlow.objects.count() == 1
flow.refresh_from_db()
assert flow.name == "Başlangıç" and flow.version == 1

# 7c. GET on stop URL by owner -> 405; flow stays active.
assert client.get(flow_stop_path(acc, flow)).status_code == 405
flow.refresh_from_db()
assert flow.stopped_at is None

# 7b. Opening and POSTing edit page of a stopped flow returns 200 with stopped message and writes nothing.
stop_recurring_flow(owner, flow_id=flow.pk, expected_version=flow.version, clock=lambda: NOW)
flow.refresh_from_db()
assert flow.stopped_at is not None

get_stopped = client.get(flow_edit_path(acc, flow))
assert get_stopped.status_code == 200
get_html = get_stopped.content.decode()
assert "durdurulmuştur; düzenlenemez" in get_html
assert f'action="{flow_edit_path(acc, flow)}"' not in get_html
assert "Değişiklikleri kaydet" not in get_html

tok, _, _ = csrf_from(detail_path(acc))
before_counts = counts()
before_state = (flow.name, flow.amount, flow.version, flow.stopped_at)
post_stopped = client.post(flow_edit_path(acc, flow), {
    "csrfmiddlewaretoken": tok,
    "name": "Değişmez",
    "direction": "add",
    "amount": "99.00",
    "schedule": "m10",
    "start_date": TODAY.isoformat(),
    "expected_version": str(flow.version),
})
assert post_stopped.status_code == 200
assert "durdurulmuştur; düzenlenemez" in post_stopped.content.decode()
flow.refresh_from_db()
assert (flow.name, flow.amount, flow.version, flow.stopped_at) == before_state
assert counts() == before_counts
''')

