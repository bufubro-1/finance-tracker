"""TASK-041: owner timezone, account money flow, undo (Geri al) and account page (TC-075, SQLite)."""

SETUP = r'''
import re, secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
import django
django.setup()
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test import Client
from django.test.utils import setup_test_environment
from django.urls import NoReverseMatch, reverse
from finance_tracker.finance_rules import local_date
from finance_tracker.django_app.models import (
    Account, Asset, BalanceObservation, HoldingObservation,
    SavingsMovement, UpdateBatch, UserSettings,
)
from finance_tracker.django_app.services import (
    BalanceChange, MovementChange, UpdateError,
    account_history, create_savings_account, get_or_create_asset,
    net_contributions, owner_today, record_balance_update,
    record_money_flow, recorded_accounts, set_account_archived,
    set_reporting_currency, undo_money_flow,
)
setup_test_environment()
User = get_user_model()
owner = User.objects.create_user("owner@example.invalid", secrets.token_urlsafe(24))
other = User.objects.create_user("other@example.invalid", secrets.token_urlsafe(24))
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
TODAY = local_date(NOW, "Europe/Istanbul")
YESTERDAY = TODAY - timedelta(days=1)
TWO_DAYS_AGO = TODAY - timedelta(days=2)
clock = lambda: NOW
def account(who=owner, name="Ana", amount="1000.00", unit="USD", when=None, **extra):
    return create_savings_account(
        who, name=name, unit=unit, opening_balance=amount,
        submission_key=uuid4(), clock=when or clock, **extra,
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
    )
'''

WEB = SETUP + r'''
NOW = datetime.now(timezone.utc)
TODAY = local_date(NOW, "Europe/Istanbul")
YESTERDAY = TODAY - timedelta(days=1)
clock = lambda: NOW
client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
client.force_login(owner)
def detail_path(acc):
    return f"/accounts/{acc.pk}/"
def undo_path(acc):
    return f"/accounts/{acc.pk}/geri-al/"
def rename_path(acc):
    return f"/accounts/{acc.pk}/ad/"
def archive_path(acc):
    return f"/accounts/{acc.pk}/arsiv/"
def csrf_from(path):
    response = client.get(path)
    assert response.status_code == 200, (path, response.status_code)
    html = response.content.decode()
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)[1]
    return token, html, response
'''


def test_money_flow_add_withdraw_counts_and_net_contributions(run_django, migrated_prototype):
    run_django(SETUP + r'''
t_open = NOW - timedelta(days=2)
acc = account(name="Birikim", amount="1000.00", unit="USD", when=lambda: t_open)
assert counts() == (1, 1, 0, 0)

# Add 200.00 -> 1200.00: exactly one batch, one observation, one movement.
r1 = record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="200.00", submission_key=uuid4(), clock=clock,
)
assert r1.created is True
assert r1.observation.cash_minor == 120000
assert r1.observation.effective_date == TODAY
assert r1.observation.supersedes_id is None
assert r1.movement.kind == "contribution"
assert r1.movement.amount == Decimal("200.00")
assert r1.movement.effective_date == TODAY
assert r1.movement.batch_id == r1.batch.pk == r1.observation.batch_id
assert fresh(acc).version == 2
assert counts() == (2, 2, 0, 1)

# Withdraw 50.00 on same date -> 1150.00; supersedes same-day tip, keeps earlier movement active.
r2 = record_money_flow(
    owner, account_id=acc.pk, expected_version=2,
    direction="withdraw", amount="50.00", submission_key=uuid4(), clock=lambda: NOW + timedelta(minutes=5),
)
assert r2.created is True
assert r2.observation.cash_minor == 115000
assert r2.observation.supersedes_id == r1.observation.pk
assert r2.observation.reason == "Para çek"
assert r2.movement.kind == "withdrawal"
assert r2.movement.amount == Decimal("50.00")
assert fresh(acc).version == 3
assert counts() == (3, 3, 0, 2)

# Earlier movement stays active (not withdrawn on same-day flow).
r1.movement.refresh_from_db()
assert r1.movement.withdrawn_at is None

# Opening is not a contribution; net_contributions counts 200 - 50 = 150.00 (15000 minor).
assert net_contributions(owner, start=TODAY - timedelta(days=3), end=TODAY) == 15000
card = recorded_accounts(owner, clock=clock)["accounts"][0]
assert card["minor"] == 115000 and card["balance"] == "1,150.00"
''')


def test_money_flow_replay_conflict_stale_excess_and_validation(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Ana", amount="100.00", unit="USD")
key = uuid4()
r1 = record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="25.00", submission_key=key, clock=clock,
)
before = counts()

# Same key and payload replays without writing anything.
replay = record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="25", submission_key=key, clock=clock,
)
assert replay.created is False
assert replay.batch.pk == r1.batch.pk
assert replay.observation.pk == r1.observation.pk
assert replay.movement.pk == r1.movement.pk
assert counts() == before and fresh(acc).version == 2

# Same key with different amount or direction raises key_conflict and writes nothing.
rejects(lambda: record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="30.00", submission_key=key, clock=clock,
), code="key_conflict")
rejects(lambda: record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="withdraw", amount="25.00", submission_key=key, clock=clock,
), code="key_conflict")
assert counts() == before and fresh(acc).version == 2

# Stale version with a new key is rejected and writes nothing.
rejects(lambda: record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="10.00", submission_key=uuid4(), clock=clock,
), code="stale", text="değişti")
assert counts() == before and fresh(acc).version == 2

# Sequential same-version race on SQLite: first succeeds, second is stale.
w1 = record_money_flow(
    owner, account_id=acc.pk, expected_version=2,
    direction="add", amount="5.00", submission_key=uuid4(), clock=clock,
)
assert w1.created and fresh(acc).version == 3
before_race = counts()
rejects(lambda: record_money_flow(
    owner, account_id=acc.pk, expected_version=2,
    direction="add", amount="5.00", submission_key=uuid4(), clock=clock,
), code="stale")
assert counts() == before_race and fresh(acc).version == 3

# Withdrawal above balance (130.00) is rejected with exact Turkish message and writes nothing.
rejects(lambda: record_money_flow(
    owner, account_id=acc.pk, expected_version=3,
    direction="withdraw", amount="130.01", submission_key=uuid4(), clock=clock,
), code="invalid", text="Çekilecek tutar bakiyeden büyük olamaz.")
assert counts() == before_race and fresh(acc).version == 3

# Exact full withdrawal to 0.00 is allowed.
zero = record_money_flow(
    owner, account_id=acc.pk, expected_version=3,
    direction="withdraw", amount="130.00", submission_key=uuid4(), clock=clock,
)
assert zero.observation.cash_minor == 0 and fresh(acc).version == 4

# Zero, negative, bad decimals, float, overflow, bad direction are all rejected.
before_bad = counts()
for bad_amount in ("0", "0.00", "-5", "1.234", "1,50", "", 1.5, "92233720368547758.08"):
    rejects(lambda a=bad_amount: record_money_flow(
        owner, account_id=acc.pk, expected_version=4,
        direction="add", amount=a, submission_key=uuid4(), clock=clock,
    ), code="invalid")
rejects(lambda: record_money_flow(
    owner, account_id=acc.pk, expected_version=4,
    direction="transfer", amount="1.00", submission_key=uuid4(), clock=clock,
), code="invalid")
assert counts() == before_bad and fresh(acc).version == 4
''')


def test_money_flow_rejects_unknown_future_archived_foreign_and_staff(run_django, migrated_prototype):
    run_django(SETUP + r'''
# 1. Legacy reporting account without an observation (unknown value).
set_reporting_currency(owner, "USD")
legacy_cash = Account.objects.create(
    owner=owner, name="LegacyCash", normalized_name="legacycash",
    kind="savings", unit="USD", created_at=NOW,
)
# 2. Non-reporting account without a holding observation (unknown value).
legacy_eur = Account.objects.create(
    owner=owner, name="LegacyEUR", normalized_name="legacyeur",
    kind="savings", unit="EUR", created_at=NOW,
)
# 3. Account with a future-dated observation.
future_acc = account(name="Future", amount="50.00", unit="USD", when=lambda: NOW - timedelta(days=1))
BalanceObservation.objects.create(
    owner=owner, account=future_acc, batch=UpdateBatch.objects.filter(owner=owner).first(),
    cash_minor=9900, effective_date=TODAY + timedelta(days=1), recorded_at=NOW,
)
# 4. Archived account.
arch = account(name="Archived", amount="50.00", unit="USD")
set_account_archived(owner, account_id=arch.pk, expected_version=1, archived=True, clock=clock)
# 5. Foreign account.
theirs = account(other, name="Foreign", amount="50.00", unit="USD")

before = counts()
for acc in (legacy_cash, legacy_eur, future_acc):
    for direction in ("add", "withdraw"):
        rejects(lambda a=acc, d=direction: record_money_flow(
            owner, account_id=a.pk, expected_version=1,
            direction=d, amount="1.00", submission_key=uuid4(), clock=clock,
        ), code="invalid")

rejects(lambda: record_money_flow(
    owner, account_id=arch.pk, expected_version=2,
    direction="add", amount="1.00", submission_key=uuid4(), clock=clock,
), code="archived")

e1 = rejects(lambda: record_money_flow(
    owner, account_id=theirs.pk, expected_version=1,
    direction="add", amount="1.00", submission_key=uuid4(), clock=clock,
), code="not_found")
e2 = rejects(lambda: record_money_flow(
    owner, account_id=10**9, expected_version=1,
    direction="add", amount="1.00", submission_key=uuid4(), clock=clock,
), code="not_found")
assert str(e1) == str(e2)
assert counts() == before

# Staff cannot call money flow services.
staff = User.objects.create_user("staff@example.invalid", secrets.token_urlsafe(24), is_staff=True)
rejects(lambda: record_money_flow(
    staff, account_id=theirs.pk, expected_version=1,
    direction="add", amount="1.00", submission_key=uuid4(), clock=clock,
), exc=PermissionDenied)
''')


def test_money_flow_gold_and_non_reporting_currency_exact(run_django, migrated_prototype):
    run_django(SETUP + r'''
gold = account(name="Altın", amount="1.0", unit="gold")
eur = account(name="Euro", amount="50.00", unit="EUR")

# Gold: add 0.12345678 g -> 1.12345678 g.
g1 = record_money_flow(
    owner, account_id=gold.pk, expected_version=1,
    direction="add", amount="0.12345678", submission_key=uuid4(), clock=clock,
)
assert g1.created and g1.observation.quantity == Decimal("1.12345678")
assert g1.movement.kind == "contribution" and g1.movement.amount == Decimal("0.12345678")
assert not BalanceObservation.objects.filter(account=gold).exists()

# Ninth decimal on gold is refused and writes nothing.
before = counts()
rejects(lambda: record_money_flow(
    owner, account_id=gold.pk, expected_version=2,
    direction="add", amount="0.123456789", submission_key=uuid4(), clock=clock,
), code="invalid")
assert counts() == before and fresh(gold).version == 2

# EUR account on USD owner writes HoldingObservation of EUR; 3rd decimal refused.
e1 = record_money_flow(
    owner, account_id=eur.pk, expected_version=1,
    direction="add", amount="25.50", submission_key=uuid4(), clock=clock,
)
assert e1.created and e1.observation.quantity == Decimal("75.50")
assert e1.observation.asset.kind == "currency" and e1.observation.asset.currency == "EUR"
assert e1.movement.amount == Decimal("25.50")
assert not BalanceObservation.objects.filter(account=eur).exists()

before_eur = counts()
rejects(lambda: record_money_flow(
    owner, account_id=eur.pk, expected_version=2,
    direction="add", amount="1.001", submission_key=uuid4(), clock=clock,
), code="invalid")
assert counts() == before_eur and fresh(eur).version == 2

# Non-reporting movements make net_contributions unknown (None).
assert net_contributions(owner, start=YESTERDAY, end=TODAY) is None
''')


def test_money_flow_holding_withdraw_excess_and_undo(run_django, migrated_prototype):
    run_django(SETUP + r'''
set_reporting_currency(owner, "USD")
gold = account(name="Altın", amount="2.5", unit="gold")
eur = account(name="Euro", amount="250.00", unit="EUR")

# Gold: withdraw 0.5 g from 2.5 g -> 2.0 g, movement is withdrawal of 0.5.
g_wd = record_money_flow(
    owner, account_id=gold.pk, expected_version=1,
    direction="withdraw", amount="0.5", submission_key=uuid4(), clock=clock,
)
assert g_wd.created is True
assert g_wd.observation.quantity == Decimal("2.0")
assert g_wd.observation.asset.kind == "gold"
assert g_wd.movement.kind == "withdrawal" and g_wd.movement.amount == Decimal("0.5")
assert fresh(gold).version == 2
assert not BalanceObservation.objects.filter(account=gold).exists()

# EUR on USD owner: withdraw 50.00 from 250.00 -> 200.00, movement is withdrawal of 50.00.
e_wd = record_money_flow(
    owner, account_id=eur.pk, expected_version=1,
    direction="withdraw", amount="50.00", submission_key=uuid4(), clock=clock,
)
assert e_wd.created is True
assert e_wd.observation.quantity == Decimal("200.00")
assert e_wd.observation.asset.kind == "currency" and e_wd.observation.asset.currency == "EUR"
assert e_wd.movement.kind == "withdrawal" and e_wd.movement.amount == Decimal("50.00")
assert fresh(eur).version == 2
assert not BalanceObservation.objects.filter(account=eur).exists()

# Excess withdrawals on both accounts are refused and write nothing.
before_excess = counts()
rejects(lambda: record_money_flow(
    owner, account_id=gold.pk, expected_version=2,
    direction="withdraw", amount="2.00000001", submission_key=uuid4(), clock=clock,
), code="invalid", text="Çekilecek tutar bakiyeden büyük olamaz.")
rejects(lambda: record_money_flow(
    owner, account_id=eur.pk, expected_version=2,
    direction="withdraw", amount="200.01", submission_key=uuid4(), clock=clock,
), code="invalid", text="Çekilecek tutar bakiyeden büyük olamaz.")
assert counts() == before_excess and fresh(gold).version == 2 and fresh(eur).version == 2

# Undo of holding withdrawals restores both values and marks movements withdrawn.
g_undo = undo_money_flow(
    owner, movement_id=g_wd.movement.pk, expected_version=2,
    submission_key=uuid4(), clock=lambda: NOW + timedelta(minutes=1),
)
assert g_undo.created is True
assert g_undo.observation.quantity == Decimal("2.5")
assert g_undo.movement.withdrawn_at is not None
assert fresh(gold).version == 3

e_undo = undo_money_flow(
    owner, movement_id=e_wd.movement.pk, expected_version=2,
    submission_key=uuid4(), clock=lambda: NOW + timedelta(minutes=2),
)
assert e_undo.created is True
assert e_undo.observation.quantity == Decimal("250.00")
assert e_undo.movement.withdrawn_at is not None
assert fresh(eur).version == 3
''')


def test_money_flow_two_same_date_additions_both_stay_active(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Nakit", amount="100.00", unit="USD", when=lambda: NOW - timedelta(days=1))
r1 = record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="40.00", submission_key=uuid4(), clock=clock,
)
r2 = record_money_flow(
    owner, account_id=acc.pk, expected_version=2,
    direction="add", amount="60.00", submission_key=uuid4(), clock=lambda: NOW + timedelta(minutes=1),
)
r1.movement.refresh_from_db()
r2.movement.refresh_from_db()
assert r1.movement.withdrawn_at is None and r2.movement.withdrawn_at is None
assert r2.observation.cash_minor == 20000
assert r2.observation.supersedes_id == r1.observation.pk
assert r2.observation.reason == "Para ekle"
assert net_contributions(owner, start=YESTERDAY, end=TODAY) == 10000
assert recorded_accounts(owner, clock=clock)["accounts"][0]["minor"] == 20000
history = account_history(owner, acc.pk)
assert all(row["status"] != "Düzeltildi" for row in history)
''')


def test_undo_money_flow_add_withdraw_replay_errors_and_guards(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Ana", amount="100.00", unit="USD", when=lambda: NOW - timedelta(days=1))
r_add = record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="50.00", submission_key=uuid4(), clock=clock,
)
r_wd = record_money_flow(
    owner, account_id=acc.pk, expected_version=2,
    direction="withdraw", amount="30.00", submission_key=uuid4(), clock=lambda: NOW + timedelta(minutes=1),
)
# Current balance: 100 + 50 - 30 = 120.00, version = 3.

# Stale version on undo is refused and writes nothing.
before_stale = counts()
rejects(lambda: undo_money_flow(
    owner, movement_id=r_add.movement.pk, expected_version=2,
    submission_key=uuid4(), clock=clock,
), code="stale", text="değişti")
r_add.movement.refresh_from_db()
assert r_add.movement.withdrawn_at is None and counts() == before_stale

# Undo add (50.00) -> 70.00, marks movement withdrawn, no new movement, bumps version.
undo_key = uuid4()
u1 = undo_money_flow(
    owner, movement_id=r_add.movement.pk, expected_version=3,
    submission_key=undo_key, clock=lambda: NOW + timedelta(minutes=2),
)
assert u1.created is True
assert u1.observation.cash_minor == 7000
assert u1.observation.supersedes_id == r_wd.observation.pk
assert u1.observation.reason == "Geri al"
assert u1.movement.pk == r_add.movement.pk and u1.movement.withdrawn_at is not None
assert fresh(acc).version == 4
assert SavingsMovement.objects.filter(account=acc).count() == 2  # no new movement

# Replay undo with same key returns stored result without writing.
before_replay = counts()
u1_replay = undo_money_flow(
    owner, movement_id=r_add.movement.pk, expected_version=3,
    submission_key=undo_key, clock=lambda: NOW + timedelta(minutes=3),
)
assert u1_replay.created is False and u1_replay.batch.pk == u1.batch.pk
assert counts() == before_replay and fresh(acc).version == 4

# Same key with another movement conflicts.
rejects(lambda: undo_money_flow(
    owner, movement_id=r_wd.movement.pk, expected_version=3,
    submission_key=undo_key, clock=clock,
), code="key_conflict")

# Second undo of same movement with a new key fails with "already undone" and writes nothing.
rejects(lambda: undo_money_flow(
    owner, movement_id=r_add.movement.pk, expected_version=4,
    submission_key=uuid4(), clock=clock,
), code="invalid", text="geri alındı")
assert counts() == before_replay and fresh(acc).version == 4

# Undo withdraw (30.00) -> 70.00 + 30.00 = 100.00.
u2 = undo_money_flow(
    owner, movement_id=r_wd.movement.pk, expected_version=4,
    submission_key=uuid4(), clock=lambda: NOW + timedelta(minutes=4),
)
assert u2.created and u2.observation.cash_minor == 10000 and fresh(acc).version == 5
assert net_contributions(owner, start=TWO_DAYS_AGO, end=TODAY) == 0

# Undo that would go negative is refused and writes nothing.
r_big = record_money_flow(
    owner, account_id=acc.pk, expected_version=5,
    direction="add", amount="200.00", submission_key=uuid4(), clock=lambda: NOW + timedelta(minutes=5),
)
# Balance = 300.00; withdraw 250.00 -> balance = 50.00; undoing +200.00 would give -150.00 -> refused!
record_money_flow(
    owner, account_id=acc.pk, expected_version=6,
    direction="withdraw", amount="250.00", submission_key=uuid4(), clock=lambda: NOW + timedelta(minutes=6),
)
before_neg = counts()
rejects(lambda: undo_money_flow(
    owner, movement_id=r_big.movement.pk, expected_version=7,
    submission_key=uuid4(), clock=clock,
), code="invalid")
r_big.movement.refresh_from_db()
assert r_big.movement.withdrawn_at is None and counts() == before_neg and fresh(acc).version == 7

# Foreign movement and internal transfer cannot be undone.
theirs = account(other, name="Foreign", amount="100.00")
their_flow = record_money_flow(
    other, account_id=theirs.pk, expected_version=1,
    direction="add", amount="10.00", submission_key=uuid4(), clock=clock,
)
e1 = rejects(lambda: undo_money_flow(
    owner, movement_id=their_flow.movement.pk, expected_version=1,
    submission_key=uuid4(), clock=clock,
), code="not_found")
e2 = rejects(lambda: undo_money_flow(
    owner, movement_id=10**9, expected_version=1,
    submission_key=uuid4(), clock=clock,
), code="not_found")
assert str(e1) == str(e2)

second = account(name="Yedek", amount="50.00")
tr = record_balance_update(
    owner,
    changes=[BalanceChange(second.pk, 1, "60.00", YESTERDAY,
                           movement=MovementChange("internal_in", "10.00", counter_account_id=acc.pk))],
    submission_key=uuid4(), clock=clock,
)
rejects(lambda: undo_money_flow(
    owner, movement_id=tr.movements[0].pk, expected_version=2,
    submission_key=uuid4(), clock=clock,
), code="invalid")

# Gold undo works with exact Decimal.
gold = account(name="Altın", amount="1.0", unit="gold")
gf = record_money_flow(
    owner, account_id=gold.pk, expected_version=1,
    direction="add", amount="0.25", submission_key=uuid4(), clock=clock,
)
gu = undo_money_flow(
    owner, movement_id=gf.movement.pk, expected_version=2,
    submission_key=uuid4(), clock=lambda: NOW + timedelta(minutes=1),
)
assert gu.created and gu.observation.quantity == Decimal("1.0") and fresh(gold).version == 3
''')


def test_owner_timezone_default_istanbul_and_local_date_boundaries(run_django, migrated_prototype):
    run_django(SETUP + r'''
# 2026-12-20T22:30Z is 2026-12-21 01:30 in Europe/Istanbul (UTC date would be 2026-12-20).
late_utc = datetime(2026, 12, 20, 22, 30, tzinfo=timezone.utc)
late_clock = lambda: late_utc

# Missing settings row defaults to Europe/Istanbul.
assert owner_today(None, late_utc) == date(2026, 12, 21)

# Opening at 22:30Z is effective 2026-12-21, and UserSettings gets default timezone Europe/Istanbul.
acc = create_savings_account(
    owner, name="Gece", unit="USD", opening_balance="500.00",
    submission_key=uuid4(), clock=late_clock,
).account
prefs = UserSettings.objects.get(owner=owner)
assert prefs.timezone == "Europe/Istanbul"
opening = BalanceObservation.objects.get(account=acc)
assert opening.effective_date == date(2026, 12, 21)

# recorded_accounts treats 2026-12-21 as eligible at 22:30Z.
rec = recorded_accounts(owner, clock=late_clock)
assert rec["accounts"][0]["minor"] == 50000
assert rec["accounts"][0]["effective_date"] == date(2026, 12, 21)

# Money flow and undo at 22:30Z are effective 2026-12-21.
flow = record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="100.00", submission_key=uuid4(), clock=late_clock,
)
assert flow.observation.effective_date == date(2026, 12, 21)
assert flow.movement.effective_date == date(2026, 12, 21)

# Future-date check in record_balance_update uses owner's local date (allows Dec 21, rejects Dec 22).
upd = record_balance_update(
    owner,
    changes=[BalanceChange(acc.pk, 2, "650.00", date(2026, 12, 21), reason="gece kontrolü")],
    submission_key=uuid4(), clock=late_clock,
)
assert upd.created
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(acc.pk, 3, "700.00", date(2026, 12, 22))],
    submission_key=uuid4(), clock=late_clock,
), code="invalid", text="gelecekte")

# Custom timezone is honored.
prefs.timezone = "America/New_York"
prefs.save(update_fields=["timezone"])
assert owner_today(prefs, datetime(2026, 12, 21, 2, 0, tzinfo=timezone.utc)) == date(2026, 12, 20)
''')


def test_web_account_page_money_flow_undo_links_and_removed_guncelle(run_django, migrated_prototype):
    run_django(WEB + r'''
# Removed route name update_account no longer resolves.
try:
    reverse("update_account", args=[1])
except NoReverseMatch:
    pass
else:
    raise AssertionError("update_account URL name must be removed")

# Create account redirects to account_detail (/accounts/<pk>/).
create_tok, create_html, _ = csrf_from("/accounts/create/")
assert "(UTC)" not in create_html and "UTC" not in create_html
res_create = client.post("/accounts/create/", {
    "csrfmiddlewaretoken": create_tok,
    "name": "Ana USD", "kind": "savings", "unit": "USD",
    "opening_balance": "1000.00", "submission_key": str(uuid4()),
})
assert res_create.status_code == 302
acc = Account.objects.get(owner=owner, name="Ana USD")
assert res_create.url.startswith(detail_path(acc)), res_create.url

# Removed /accounts/<pk>/guncelle/ returns 404 on GET and POST.
assert client.get(f"/accounts/{acc.pk}/guncelle/").status_code == 404
assert client.post(f"/accounts/{acc.pk}/guncelle/", {"csrfmiddlewaretoken": create_tok}).status_code == 404

# Create second account and foreign account to verify isolation and links.
second = account(name="Altın Hesabı", amount="2.0", unit="gold")
theirs = account(other, name="Foreign Acc", amount="999.00", unit="USD")
their_flow = record_money_flow(
    other, account_id=theirs.pk, expected_version=1,
    direction="add", amount="10.00", submission_key=uuid4(), clock=clock,
)

# Hesaplar and Overview links point to /accounts/<pk>/ and drop "(UTC)" date wording.
accounts_html = client.get("/accounts/").content.decode()
assert f'href="{detail_path(acc)}"' in accounts_html
assert f'href="{detail_path(second)}"' in accounts_html
assert "/guncelle/" not in accounts_html and "(deneme için UTC)" not in accounts_html
overview_html = client.get("/").content.decode()
assert f'href="{detail_path(acc)}"' in overview_html
assert f'href="{detail_path(second)}"' in overview_html

# GET /accounts/<pk>/ shows header, balance, Para ekle/Para çek, Akış with Açılış, no (UTC), no-store.
tok, html, page_res = csrf_from(detail_path(acc))
assert "no-store" in page_res["Cache-Control"]
assert "Ana USD" in html and "Birikim" in html and "Birim: USD" in html and "USD 1,000.00" in html
assert "Para ekle" in html and "Para çek" in html and "Akış" in html and "Açılış" in html
assert "(UTC)" not in html and "Foreign Acc" not in html and "Altın Hesabı" not in html
assert "holdings.js" not in html

# Gold account help text mentions grams.
_, gold_html, _ = csrf_from(detail_path(second))
assert "gram" in gold_html.lower() and "2 Gram altın" in gold_html

# Para ekle POST + PRG redirect.
key1 = re.search(r'name="submission_key" value="([^"]+)"', html)[1]
add_res = client.post(detail_path(acc), {
    "csrfmiddlewaretoken": tok, "amount": "200.00", "direction": "add",
    "expected_version": "1", "submission_key": key1,
})
assert add_res.status_code == 302 and add_res.url.startswith(detail_path(acc))
tok2, html2, _ = csrf_from(detail_path(acc))
assert "USD 1,200.00" in html2 and "Para eklendi" in html2 and "USD 200.00" in html2
assert "Açılış" in html2 and "Geri al" in html2
assert "Düzeltildi" not in html2 and ">Durum<" not in html2 and ">Neden<" not in html2

# Para çek POST + PRG redirect.
key2 = re.search(r'name="submission_key" value="([^"]+)"', html2)[1]
wd_res = client.post(detail_path(acc), {
    "csrfmiddlewaretoken": tok2, "amount": "50.00", "direction": "withdraw",
    "expected_version": "2", "submission_key": key2,
})
assert wd_res.status_code == 302 and wd_res.url.startswith(detail_path(acc))
tok3, html3, _ = csrf_from(detail_path(acc))
assert "USD 1,150.00" in html3 and "Para çekildi" in html3 and "USD 50.00" in html3
assert "Düzeltildi" not in html3

# Akış lists only this account's entries, newest first, one row per balance+movement.
tbody = re.search(r"<tbody>(.*?)</tbody>", html3, re.S)[1]
rows = re.findall(r"<tr[^>]*>.*?</tr>", tbody, re.S)
assert len(rows) == 3  # withdraw 50, add 200, opening 1000
assert "Para çekildi" in rows[0] and "1,150.00" in rows[0]
assert "Para eklendi" in rows[1] and "1,200.00" in rows[1]
assert "Açılış" in rows[2] and "1,000.00" in rows[2]

# Invalid input keeps value and writes nothing.
before_bad = counts()
bad_res = client.post(detail_path(acc), {
    "csrfmiddlewaretoken": tok3, "amount": "5000.00", "direction": "withdraw",
    "expected_version": "3", "submission_key": str(uuid4()),
})
assert bad_res.status_code == 200
bad_html = bad_res.content.decode()
assert "Çekilecek tutar bakiyeden büyük olamaz." in bad_html and 'value="5000.00"' in bad_html
assert counts() == before_bad

# Stale version shows stale message with fresh-reload link.
stale_res = client.post(detail_path(acc), {
    "csrfmiddlewaretoken": tok3, "amount": "10.00", "direction": "add",
    "expected_version": "1", "submission_key": str(uuid4()),
})
assert stale_res.status_code == 200
stale_html = stale_res.content.decode()
assert "değişti" in stale_html and f'href="{detail_path(acc)}"' in stale_html

# Geri al POST works, redirects, updates balance, shows "(geri alındı)".
add_mov = SavingsMovement.objects.get(account=acc, kind="contribution")
undo_res = client.post(undo_path(acc), {
    "csrfmiddlewaretoken": tok3,
    "movement_id": str(add_mov.pk),
    "expected_version": "3",
    "submission_key": str(uuid4()),
})
assert undo_res.status_code == 302 and undo_res.url.startswith(detail_path(acc))
_, after_undo, _ = csrf_from(detail_path(acc))
assert "USD 950.00" in after_undo and "Geri alındı" in after_undo and "(geri alındı)" in after_undo
assert "Düzeltildi" not in after_undo
undo_tbody = re.search(r"<tbody>(.*?)</tbody>", after_undo, re.S)[1]
undo_rows = re.findall(r"<tr[^>]*>.*?</tr>", undo_tbody, re.S)
assert len(undo_rows) == 4
assert "Geri alındı" in undo_rows[0] and "950.00" in undo_rows[0]
assert "Para çekildi" in undo_rows[1] and "1,150.00" in undo_rows[1]
assert "Para eklendi" in undo_rows[2] and "(geri alındı)" in undo_rows[2] and "1,200.00" in undo_rows[2]
assert "Açılış" in undo_rows[3] and "1,000.00" in undo_rows[3]

# 404s for foreign account and foreign movement.
assert client.get(detail_path(theirs)).status_code == 404
assert client.post(detail_path(theirs), {
    "csrfmiddlewaretoken": tok3, "amount": "1.00", "direction": "add",
    "expected_version": "1", "submission_key": str(uuid4()),
}).status_code == 404
assert client.post(undo_path(theirs), {
    "csrfmiddlewaretoken": tok3, "movement_id": str(their_flow.movement.pk),
    "expected_version": "2", "submission_key": str(uuid4()),
}).status_code == 404
assert client.post(undo_path(acc), {
    "csrfmiddlewaretoken": tok3, "movement_id": str(their_flow.movement.pk),
    "expected_version": "4", "submission_key": str(uuid4()),
}).status_code == 404

# Unknown-value account shows "Bilinmiyor" and offers no money-flow form.
unknown_acc = Account.objects.create(
    owner=owner, name="Bilinmeyen", normalized_name="bilinmeyen",
    kind="savings", unit="USD", created_at=NOW,
)
_, unk_html, _ = csrf_from(detail_path(unknown_acc))
assert "Bilinmiyor" in unk_html and 'name="amount"' not in unk_html

# Rename and archive work from /accounts/<pk>/ and redirect back to /accounts/<pk>/.
tok_cur, _, _ = csrf_from(detail_path(acc))
ren_res = client.post(rename_path(acc), {
    "csrfmiddlewaretoken": tok_cur, "name": "Yeni Ad", "expected_version": "4",
})
assert ren_res.status_code == 302 and ren_res.url.startswith(detail_path(acc))
assert fresh(acc).name == "Yeni Ad"

tok_cur, _, _ = csrf_from(detail_path(acc))
arc_res = client.post(archive_path(acc), {
    "csrfmiddlewaretoken": tok_cur, "archived": "1", "expected_version": "5",
})
assert arc_res.status_code == 302 and arc_res.url.startswith(detail_path(acc))
_, arc_html, _ = csrf_from(detail_path(acc))
assert "Arşivlendi" in arc_html and 'name="amount"' not in arc_html and undo_path(acc) not in arc_html

# CSRF and staff guards.
assert client.post(detail_path(second), {"amount": "1", "direction": "add", "expected_version": "1", "submission_key": str(uuid4())}).status_code == 403
assert client.post(undo_path(second), {"movement_id": "1", "expected_version": "1", "submission_key": str(uuid4())}).status_code == 403
staff = User.objects.create_user("admin2@example.invalid", secrets.token_urlsafe(24), is_staff=True)
sc = Client(HTTP_HOST="127.0.0.1"); sc.force_login(staff)
assert sc.get(detail_path(second)).status_code == 403
assert sc.post(detail_path(second), {}).status_code == 403
assert sc.post(undo_path(second), {}).status_code == 403
''')


def test_undo_money_flow_rejects_archived_account(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Arşivli", amount="100.00", unit="USD")
added = record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="25.00", submission_key=uuid4(), clock=clock,
)
set_account_archived(owner, account_id=acc.pk, expected_version=2, archived=True, clock=clock)
before = counts()

rejects(lambda: undo_money_flow(
    owner, movement_id=added.movement.pk, expected_version=3,
    submission_key=uuid4(), clock=clock,
), code="archived")
added.movement.refresh_from_db()
assert added.movement.withdrawn_at is None
assert counts() == before and fresh(acc).version == 3
''')


def test_undo_money_flow_later_local_day_creates_new_root(run_django, migrated_prototype):
    run_django(SETUP + r'''
day0 = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
day1 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
day2 = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
day1_date = local_date(day1, "Europe/Istanbul")
day2_date = local_date(day2, "Europe/Istanbul")
assert day1_date == date(2026, 12, 20) and day2_date == date(2026, 12, 21)

acc = account(name="Nakit", amount="1000.00", unit="USD", when=lambda: day0)
r_add = record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="200.00", submission_key=uuid4(), clock=lambda: day1,
)
assert r_add.observation.effective_date == day1_date

undone = undo_money_flow(
    owner, movement_id=r_add.movement.pk, expected_version=2,
    submission_key=uuid4(), clock=lambda: day2,
)
assert undone.created is True
assert undone.observation.effective_date == day2_date
assert undone.observation.supersedes_id is None
assert undone.observation.reason == "Geri al"
assert undone.observation.cash_minor == 100000
assert fresh(acc).version == 3

# Day-1 observation stays active (not superseded) and the movement is withdrawn.
assert not BalanceObservation.objects.filter(account=acc, supersedes=r_add.observation).exists()
history = account_history(owner, acc.pk)
day1_rows = [row for row in history if row["effective_date"] == day1_date]
assert len(day1_rows) == 1
assert day1_rows[0]["superseded"] is False and day1_rows[0]["status"] == "Etkin"
r_add.movement.refresh_from_db()
assert r_add.movement.withdrawn_at == day2
assert recorded_accounts(owner, clock=lambda: day2)["accounts"][0]["minor"] == 100000

# Same behavior for a holding account (gold) on a later local day.
gold = account(name="Altın", amount="2.5", unit="gold", when=lambda: day0)
g_add = record_money_flow(
    owner, account_id=gold.pk, expected_version=1,
    direction="add", amount="0.5", submission_key=uuid4(), clock=lambda: day1,
)
g_undo = undo_money_flow(
    owner, movement_id=g_add.movement.pk, expected_version=2,
    submission_key=uuid4(), clock=lambda: day2,
)
assert g_undo.created is True
assert g_undo.observation.effective_date == day2_date
assert g_undo.observation.supersedes_id is None
assert g_undo.observation.reason == "Geri al"
assert g_undo.observation.quantity == Decimal("2.5")
assert not HoldingObservation.objects.filter(account=gold, supersedes=g_add.observation).exists()
g_add.movement.refresh_from_db()
assert g_add.movement.withdrawn_at == day2
''')


def test_web_undo_money_flow_error_paths(run_django, migrated_prototype):
    run_django(WEB + r'''
acc = account(name="Hata Testi", amount="1000.00", unit="USD")
added = record_money_flow(
    owner, account_id=acc.pk, expected_version=1,
    direction="add", amount="100.00", submission_key=uuid4(), clock=clock,
)
before = counts()
tok, _, _ = csrf_from(detail_path(acc))

# Missing movement_id re-renders with error and writes nothing.
res_missing = client.post(undo_path(acc), {
    "csrfmiddlewaretoken": tok,
    "expected_version": "2",
    "submission_key": str(uuid4()),
})
assert res_missing.status_code == 200
html_missing = res_missing.content.decode()
assert "Geri alma bilgileri geçersiz." in html_missing
assert "Formu güncel bilgilerle yeniden aç" not in html_missing

# Garbage movement_id re-renders with error and writes nothing.
res_garbage = client.post(undo_path(acc), {
    "csrfmiddlewaretoken": tok,
    "movement_id": "not-a-number",
    "expected_version": "2",
    "submission_key": str(uuid4()),
})
assert res_garbage.status_code == 200
html_garbage = res_garbage.content.decode()
assert "Geri alma bilgileri geçersiz." in html_garbage
assert "Formu güncel bilgilerle yeniden aç" not in html_garbage
assert counts() == before and fresh(acc).version == 2

# Stale expected_version shows stale message with reload link and writes nothing.
res_stale = client.post(undo_path(acc), {
    "csrfmiddlewaretoken": tok,
    "movement_id": str(added.movement.pk),
    "expected_version": "1",
    "submission_key": str(uuid4()),
})
assert res_stale.status_code == 200
html_stale = res_stale.content.decode()
assert "değişti" in html_stale
assert f'href="{detail_path(acc)}">Formu güncel bilgilerle yeniden aç</a>' in html_stale
added.movement.refresh_from_db()
assert added.movement.withdrawn_at is None
assert counts() == before and fresh(acc).version == 2
''')
