"""TASK-028: classified savings updates, replay, corrections, attribution and web form (SQLite)."""

SETUP = r'''
import hashlib, json, re, secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import Client
from django.test.utils import setup_test_environment
from finance_tracker.finance_rules import Attribution, AttributionStatus, MovementKind, local_date
from finance_tracker.django_app.models import (
    Account, BalanceObservation, HoldingObservation, SavingsMovement, UpdateBatch,
)
from finance_tracker.django_app.services import (
    BalanceChange, HoldingChange, MovementChange, UpdateError,
    account_history, capture_snapshots, compare_snapshots, create_savings_account,
    get_or_create_asset, net_contributions, record_account_update,
    record_balance_update, recorded_accounts, set_account_archived,
)
setup_test_environment()
User = get_user_model()
owner = User.objects.create_user("owner@example.invalid", secrets.token_urlsafe(24))
other = User.objects.create_user("other@example.invalid", secrets.token_urlsafe(24))
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
TODAY = NOW.date()
YESTERDAY = TODAY - timedelta(days=1)
TWO_DAYS_AGO = TODAY - timedelta(days=2)
GRAM = {"kind": "gold", "unit": "gram"}
clock = lambda: NOW
def account(who=owner, name="A", amount="10000.00", unit="USD", **extra):
    return create_savings_account(who, name=name, unit=unit, opening_balance=amount,
                                  submission_key=uuid4(), clock=clock, **extra).account
def fresh(acc):
    return Account.objects.get(pk=acc.pk)
def rejects(fn, exc=UpdateError, code=None, text=None):
    try:
        fn()
    except exc as error:
        assert code is None or error.code == code, (error.code, str(error))
        assert text is None or text in str(error), str(error)
        return error
    raise AssertionError("expected rejection")
def counts():
    return (UpdateBatch.objects.count(), BalanceObservation.objects.count(),
            HoldingObservation.objects.count(), SavingsMovement.objects.count())
'''

WEB = SETUP + r'''
NOW = datetime.now(timezone.utc)
TODAY = local_date(NOW, "Europe/Istanbul")
YESTERDAY = TODAY - timedelta(days=1)
TWO_DAYS_AGO = TODAY - timedelta(days=2)
clock = lambda: NOW - timedelta(days=3)
client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
client.force_login(owner)
def path(acc):
    return f"/accounts/{acc.pk}/"
def page_tokens(acc):
    response = client.get(path(acc))
    assert response.status_code == 200
    html = response.content.decode()
    return {name: re.search(rf'name="{name}" value="([^"]+)"', html)[1]
            for name in ("csrfmiddlewaretoken", "expected_version")}, html
'''


def test_tc060_contribution_withdrawal_internal_and_unknown_attribution(run_django, migrated_prototype):
    run_django(SETUP + r'''
start_clock = lambda: NOW - timedelta(days=3)
a = create_savings_account(owner, name="Ana", unit="USD", opening_balance="10000.00",
                           submission_key=uuid4(), clock=start_clock).account
b = create_savings_account(owner, name="Yedek", unit="USD", opening_balance="2000.00",
                           submission_key=uuid4(), clock=start_clock).account
theirs = create_savings_account(other, name="Foreign", unit="USD", opening_balance="500.00",
                                submission_key=uuid4(), clock=start_clock).account

# TC-060: 10000.00 -> 11200.00 with contribution 1000.00 keeps balance at 11200.00 (not 12200.00).
res = record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 1, "11200.00", TWO_DAYS_AGO,
                           movement=MovementChange("contribution", "1000.00"))],
    submission_key=uuid4(), clock=clock,
)
assert res.created and len(res.movements) == 1
assert res.observations[0].cash_minor == 1120000
assert res.movements[0].amount == Decimal("1000.00") and type(res.movements[0].amount) is Decimal
assert res.movements[0].kind == "contribution"
with connection.cursor() as c:
    c.execute("select distinct typeof(amount) from django_app_savingsmovement")
    assert c.fetchall() == [("text",)]
assert res.movements[0].rule_kind is MovementKind.CONTRIBUTION
assert res.movements[0].effective_date == TWO_DAYS_AGO
a_card = next(c for c in recorded_accounts(owner, clock=lambda: NOW)["accounts"] if c["id"] == a.pk)
assert a_card["balance"] == "11,200.00"
assert recorded_accounts(owner, clock=clock)["total_balance"] == "13,200.00"
net1 = net_contributions(owner, start=TODAY - timedelta(days=3), end=TODAY)
assert net1 == 100000 and type(net1) is int

# Withdrawal reduces net external contributions and never alters cash_minor.
record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 2, "10950.00", YESTERDAY,
                           movement=MovementChange("withdrawal", "250.00"))],
    submission_key=uuid4(), clock=clock,
)
assert recorded_accounts(owner, clock=clock)["accounts"][0]["balance"] == "10,950.00"
assert net_contributions(owner, start=TODAY - timedelta(days=3), end=TODAY) == 75000

# Internal transfers between owned accounts count as 0 in net_contributions; counter-account version stays 1.
r_out = record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 3, "10450.00", TODAY,
                           movement=MovementChange("internal_out", "500.00", counter_account_id=b.pk))],
    submission_key=uuid4(), clock=clock,
)
assert r_out.movements[0].rule_kind is MovementKind.INTERNAL
assert fresh(a).version == 4 and fresh(b).version == 1
r_in = record_balance_update(
    owner,
    changes=[BalanceChange(b.pk, 1, "2500.00", TODAY,
                           movement=MovementChange("internal_in", "500.00", counter_account_id=a.pk))],
    submission_key=uuid4(), clock=clock,
)
assert r_in.movements[0].rule_kind is MovementKind.INTERNAL
assert net_contributions(owner, start=TODAY - timedelta(days=3), end=TODAY) == 75000

# Other owner's contribution is isolated.
record_balance_update(
    other,
    changes=[BalanceChange(theirs.pk, 1, "900.00", YESTERDAY,
                           movement=MovementChange("contribution", "400.00"))],
    submission_key=uuid4(), clock=clock,
)
assert net_contributions(owner, start=TODAY - timedelta(days=3), end=TODAY) == 75000
assert net_contributions(other, start=TODAY - timedelta(days=3), end=TODAY) == 40000

# Boundary: start < effective_date <= end.
assert net_contributions(owner, start=TWO_DAYS_AGO, end=YESTERDAY) == -25000
assert net_contributions(owner, start=TODAY - timedelta(days=3), end=TWO_DAYS_AGO) == 100000
assert net_contributions(owner, start=TODAY, end=TODAY) == 0

# Unclassified update: without the owner's confirmation the attribution of two saved points is UNKNOWN.
record_balance_update(
    owner,
    changes=[BalanceChange(b.pk, 2, "2600.00", YESTERDAY)],
    submission_key=uuid4(), clock=clock,
)
next_day = lambda: clock() + timedelta(days=1)
capture_snapshots(owner, clock=clock); capture_snapshots(owner, clock=next_day)
attr = compare_snapshots(owner, start=TODAY, end=TODAY + timedelta(days=1), clock=next_day)["attribution"]
assert attr == Attribution(AttributionStatus.UNKNOWN, None)
''')


def test_opening_balance_is_not_a_contribution(run_django, migrated_prototype):
    run_django(SETUP + r'''
account(name="OpeningOnly", amount="10000.00")
assert SavingsMovement.objects.count() == 0
assert net_contributions(owner, start=YESTERDAY, end=TODAY) == 0
''')


def test_replay_and_key_conflict_for_movements(run_django, migrated_prototype):
    run_django(SETUP + r'''
def sha(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()

a = account(name="A", amount="1000.00")
b = account(name="B", amount="500.00")
key = uuid4()
first = record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 1, "1200.00", YESTERDAY,
                           movement=MovementChange("contribution", "200.00"))],
    submission_key=key, clock=clock,
)
expected_fp = sha({
    "kind": "balance_update",
    "items": [[a.pk, 1, 120000, YESTERDAY.isoformat(), "", ["m", "contribution", "200", None]]],
})
assert first.batch.fingerprint == expected_fp
before = counts()
again = record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 1, "1200", YESTERDAY,
                           movement=MovementChange("contribution", "200"))],
    submission_key=key, clock=clock,
)
assert not again.created and again.batch.pk == first.batch.pk
assert [m.pk for m in again.movements] == [m.pk for m in first.movements]
assert counts() == before and fresh(a).version == 2

for changed in (
    MovementChange("contribution", "201.00"),
    MovementChange("withdrawal", "200.00"),
    MovementChange("internal_in", "200.00", counter_account_id=b.pk),
    None,
):
    rejects(
        lambda m=changed: record_balance_update(
            owner,
            changes=[BalanceChange(a.pk, 1, "1200.00", YESTERDAY, movement=m)],
            submission_key=key, clock=clock,
        ),
        code="key_conflict",
    )
assert counts() == before and fresh(a).version == 2
''')


def test_replay_and_key_conflict_checks_counter_account(run_django, migrated_prototype):
    run_django(SETUP + r'''
a = account(name="A", amount="1000.00")
b = account(name="B", amount="500.00")
c = account(name="C", amount="500.00")
key = uuid4()
first = record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 1, "950.00", YESTERDAY,
                           movement=MovementChange("internal_out", "50.00", counter_account_id=b.pk))],
    submission_key=key, clock=clock,
)
assert first.created and SavingsMovement.objects.count() == 1
before = counts()
again = record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 1, "950.00", YESTERDAY,
                           movement=MovementChange("internal_out", "50.00", counter_account_id=b.pk))],
    submission_key=key, clock=clock,
)
assert again.created is False and again.batch.pk == first.batch.pk
assert [m.pk for m in again.movements] == [m.pk for m in first.movements]
assert SavingsMovement.objects.count() == 1 and counts() == before and fresh(a).version == 2

rejects(
    lambda: record_balance_update(
        owner,
        changes=[BalanceChange(a.pk, 1, "950.00", YESTERDAY,
                               movement=MovementChange("internal_out", "50.00", counter_account_id=c.pk))],
        submission_key=key, clock=clock,
    ),
    code="key_conflict",
)
assert SavingsMovement.objects.count() == 1 and counts() == before and fresh(a).version == 2
''')


def test_old_fingerprint_replay_compatibility(run_django, migrated_prototype):
    run_django(SETUP + r'''
def sha(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()

acc = account(name="Compat", amount="100.00")
gold_acc = create_savings_account(
    owner, name="CompatGold", unit="gold", opening_balance="1.0",
    submission_key=uuid4(), clock=lambda: NOW - timedelta(days=3),
).account
gram = get_or_create_asset(owner, **GRAM)

# 1) Cash-only submission keeps baseline fingerprint shape.
k_cash = uuid4()
c_cash = [BalanceChange(acc.pk, 1, "150.00", TWO_DAYS_AGO)]
r_cash = record_balance_update(owner, changes=c_cash, submission_key=k_cash, clock=clock)
expected_cash = sha({"kind": "balance_update", "items": [[acc.pk, 1, 15000, TWO_DAYS_AGO.isoformat(), ""]]})
assert r_cash.batch.fingerprint == expected_cash
assert not record_balance_update(owner, changes=c_cash, submission_key=k_cash, clock=clock).created

# 2) Set-holding submission on a gold account keeps baseline fingerprint shape.
k_set = uuid4()
c_set = [BalanceChange(gold_acc.pk, 1, None, TWO_DAYS_AGO, "", (HoldingChange(gram.pk, "2.50", "set"),))]
r_set = record_balance_update(owner, changes=c_set, submission_key=k_set, clock=clock)
expected_set = sha({"kind": "balance_update", "items": [[gold_acc.pk, 1, None, TWO_DAYS_AGO.isoformat(), "", [[gram.pk, "2.5"]]]]})
assert r_set.batch.fingerprint == expected_set
assert not record_balance_update(owner, changes=c_set, submission_key=k_set, clock=clock).created

# 3) Add-holding submission on a gold account keeps baseline fingerprint shape.
k_add = uuid4()
c_add = [BalanceChange(gold_acc.pk, 2, None, YESTERDAY, "", (HoldingChange(gram.pk, "1.25", "add"),))]
r_add = record_balance_update(owner, changes=c_add, submission_key=k_add, clock=clock)
expected_add = sha({"kind": "balance_update", "items": [[gold_acc.pk, 2, None, YESTERDAY.isoformat(), "", [[gram.pk, "+1.25"]]]]})
assert r_add.batch.fingerprint == expected_add
assert not record_balance_update(owner, changes=c_add, submission_key=k_add, clock=clock).created
''')


def test_movement_validation_ownership_and_db_checks(run_django, migrated_prototype):
    run_django(SETUP + r'''
a = account(name="A", amount="100.00")
b = account(name="B", amount="100.00")
archived = account(name="Old", amount="100.00")
set_account_archived(owner, account_id=archived.pk, expected_version=1, archived=True, clock=clock)
theirs = account(other, name="Foreign", amount="100.00")
gram = get_or_create_asset(owner, **GRAM)
before = counts()

# Movement without cash (even when holdings are present) is rejected.
rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(a.pk, 1, None, YESTERDAY, "", (HoldingChange(gram.pk, "1"),),
                                  movement=MovementChange("contribution", "10.00"))],
    submission_key=uuid4(), clock=clock,
), code="invalid")

# Bad amounts: zero, negative, excess precision, comma, float, bool, empty.
for bad_amount in ("0", "0.00", "-10.00", "1.005", "1.000", "1,50", 10.0, True, "", Decimal("0"), Decimal("-1")):
    rejects(lambda val=bad_amount: record_balance_update(
        owner, changes=[BalanceChange(a.pk, 1, "110.00", YESTERDAY,
                                      movement=MovementChange("contribution", val))],
        submission_key=uuid4(), clock=clock,
    ), code="invalid")

# Unknown kind, missing/invalid counter for internal, counter on non-internal, counter == account.
for bad_movement in (
    MovementChange("gift", "10.00"),
    MovementChange("internal_in", "10.00"),
    MovementChange("internal_out", "10.00", counter_account_id=None),
    MovementChange("internal_in", "10.00", counter_account_id=True),
    MovementChange("internal_in", "10.00", counter_account_id=a.pk),
    MovementChange("internal_out", "10.00", counter_account_id=a.pk),
    MovementChange("contribution", "10.00", counter_account_id=b.pk),
    MovementChange("withdrawal", "10.00", counter_account_id=b.pk),
    "not-a-movement",
):
    rejects(lambda m=bad_movement: record_balance_update(
        owner, changes=[BalanceChange(a.pk, 1, "110.00", YESTERDAY, movement=m)],
        submission_key=uuid4(), clock=clock,
    ), code="invalid")

# Foreign vs nonexistent counter-account yield the exact same not_found error as a foreign account.
e_foreign_acc = rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(theirs.pk, 1, "110.00", YESTERDAY)],
    submission_key=uuid4(), clock=clock,
), code="not_found")
e_foreign_cnt = rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(a.pk, 1, "110.00", YESTERDAY,
                                  movement=MovementChange("internal_in", "10.00", counter_account_id=theirs.pk))],
    submission_key=uuid4(), clock=clock,
), code="not_found")
e_missing_cnt = rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(a.pk, 1, "110.00", YESTERDAY,
                                  movement=MovementChange("internal_in", "10.00", counter_account_id=10**9))],
    submission_key=uuid4(), clock=clock,
), code="not_found")
assert str(e_foreign_acc) == str(e_foreign_cnt) == str(e_missing_cnt)

# Archived counter-account is rejected with code="archived".
rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(a.pk, 1, "110.00", YESTERDAY,
                                  movement=MovementChange("internal_out", "10.00", counter_account_id=archived.pk))],
    submission_key=uuid4(), clock=clock,
), code="archived")

assert counts() == before and fresh(a).version == 1

# SQLite CHECK constraints directly on SavingsMovement.
batch = UpdateBatch.objects.filter(owner=owner).first()
base = dict(owner=owner, account=a, batch=batch, effective_date=YESTERDAY, recorded_at=NOW)
for name, fields in (
    ("movement_amount_positive", dict(kind="contribution", amount=Decimal("0"), counter_account=None)),
    ("movement_amount_positive", dict(kind="contribution", amount=Decimal("-5"), counter_account=None)),
    ("movement_known_kind", dict(kind="bonus", amount=Decimal("100"), counter_account=None)),
    ("movement_internal_counter_account", dict(kind="internal_in", amount=Decimal("100"), counter_account=None)),
    ("movement_internal_counter_account", dict(kind="contribution", amount=Decimal("100"), counter_account=b)),
    ("movement_distinct_counter_account", dict(kind="internal_out", amount=Decimal("100"), counter_account=a)),
):
    try:
        with transaction.atomic():
            SavingsMovement.objects.create(**base, **fields)
    except IntegrityError as error:
        assert name in str(error), (name, str(error))
    else:
        raise AssertionError(f"accepted {name}: {fields}")
''')


def test_net_contributions_exact_decimal_conversion(run_django, migrated_prototype):
    run_django(SETUP + r'''
a = account(name="Exact", amount="1000.00")
record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 1, "1012.34", TWO_DAYS_AGO,
                           movement=MovementChange("contribution", "12.34"))],
    submission_key=uuid4(), clock=clock,
)
record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 2, "1012.33", YESTERDAY,
                           movement=MovementChange("withdrawal", "0.01"))],
    submission_key=uuid4(), clock=clock,
)
total = net_contributions(owner, start=TODAY - timedelta(days=3), end=TODAY)
assert total == 1233 and type(total) is int

# Trailing zeros (as PostgreSQL numeric(38, 8) returns) still convert cleanly to exact int minor units.
batch = UpdateBatch.objects.filter(owner=owner).first()
SavingsMovement.objects.create(
    owner=owner, account=a, batch=batch, kind="contribution",
    amount=Decimal("100.00000000"), effective_date=TODAY, recorded_at=NOW,
)
total2 = net_contributions(owner, start=TODAY - timedelta(days=3), end=TODAY)
assert total2 == 11233 and type(total2) is int

# A sub-minor Decimal amount (non-integral at reporting currency scale) is rejected, never rounded.
SavingsMovement.objects.create(
    owner=owner, account=a, batch=batch, kind="contribution",
    amount=Decimal("1.005"), effective_date=TODAY, recorded_at=NOW,
)
rejects(lambda: net_contributions(owner, start=TODAY - timedelta(days=3), end=TODAY), exc=ValueError)
''')


def test_correction_withdraws_earlier_movement_and_history_shows_movements(run_django, migrated_prototype):
    run_django(SETUP + r'''
a = account(name="Ana", amount="1000.00")
b = account(name="Yedek", amount="500.00")
t1 = NOW - timedelta(hours=3)
t2 = NOW - timedelta(hours=2)
t3 = NOW - timedelta(hours=1)

# Initial movement on YESTERDAY.
first = record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 1, "1500.00", YESTERDAY,
                           movement=MovementChange("contribution", "500.00"))],
    submission_key=uuid4(), clock=lambda: t1,
)
m1 = first.movements[0]
assert m1.withdrawn_at is None
assert net_contributions(owner, start=TWO_DAYS_AGO, end=TODAY) == 50000

# Refused holding update on a reporting-currency account does not withdraw the cash movement.
rejects(lambda: record_account_update(
    owner, account_id=a.pk, expected_version=2, effective_date=YESTERDAY,
    submission_key=uuid4(), holdings=[(GRAM, "1")], clock=lambda: t1 + timedelta(minutes=5),
))
m1.refresh_from_db()
assert m1.withdrawn_at is None

# Same-date cash correction with a new movement withdraws m1 and replaces it.
second = record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 2, "1300.00", YESTERDAY, reason="tutar düzeltme",
                           movement=MovementChange("contribution", "300.00"))],
    submission_key=uuid4(), clock=lambda: t2,
)
m1.refresh_from_db()
m2 = second.movements[0]
assert m1.withdrawn_at == t2 and m2.withdrawn_at is None
assert net_contributions(owner, start=TWO_DAYS_AGO, end=TODAY) == 30000

# Account history: still one row per observation, balance rows carry additive "movement" key.
rows = account_history(owner, a.pk)
balance_rows = [r for r in rows if r["kind_label"] == "Nakit"]
assert len(balance_rows) == 3  # opening (TODAY) + correction (YESTERDAY) + superseded (YESTERDAY)
by_value = {r["value"]: r for r in balance_rows}
assert by_value["1,000.00"]["movement"] is None
assert by_value["1,300.00"]["movement"] == {
    "kind": "contribution", "kind_label": "Katkı", "amount": "300.00",
    "counter_account": None, "withdrawn": False,
}
assert by_value["1,500.00"]["movement"] == {
    "kind": "contribution", "kind_label": "Katkı", "amount": "500.00",
    "counter_account": None, "withdrawn": True,
}

# Same-date cash correction without a movement withdraws m2 and keeps m1's original withdrawn_at.
record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 3, "1250.00", YESTERDAY, reason="sınıflandırma kaldırıldı")],
    submission_key=uuid4(), clock=lambda: t3,
)
m1.refresh_from_db()
m2.refresh_from_db()
assert m1.withdrawn_at == t2 and m2.withdrawn_at == t3
assert net_contributions(owner, start=TWO_DAYS_AGO, end=TODAY) == 0

# Internal transfer row carries counter-account name in history.
record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 4, "1150.00", TWO_DAYS_AGO,
                           movement=MovementChange("internal_out", "100.00", counter_account_id=b.pk))],
    submission_key=uuid4(), clock=clock,
)
transfer_row = next(r for r in account_history(owner, a.pk) if r["value"] == "1,150.00")
assert transfer_row["movement"] == {
    "kind": "internal_out", "kind_label": "Transfer (giden)", "amount": "100.00",
    "counter_account": "Yedek", "withdrawn": False,
}
''')


def test_web_account_detail_rejects_balance_and_movement_post_and_renders_service_history(run_django, migrated_prototype):
    run_django(WEB + r'''
a = account(name="Ana", amount="10000.00")
b = account(name="<b>Yedek</b>", amount="2000.00")

# GET has no balance form or movement input fields.
tokens, html = page_tokens(a)
assert "Yeni bakiye" not in html and "Değişikliğin kaynağı" not in html
for field_name in ("balance", "effective_date", "reason", "movement_kind", "movement_amount", "movement_counter_account"):
    assert f'name="{field_name}"' not in html

# POST carrying old balance and movement fields writes nothing.
before = counts()
res = client.post(path(a), {
    **tokens, "effective_date": YESTERDAY.isoformat(), "balance": "11200.00",
    "reason": "", "submission_key": str(uuid4()),
    "movement_kind": "contribution", "movement_amount": "1000.00", "movement_counter_account": str(b.pk),
})
assert res.status_code == 200
assert counts() == before and fresh(a).version == 1
assert SavingsMovement.objects.count() == 0
a_card = next(c for c in recorded_accounts(owner, clock=lambda: NOW)["accounts"] if c["id"] == a.pk)
assert a_card["balance"] == "10,000.00"

# Movements recorded through the service still render under their balance row in history.
record_balance_update(
    owner,
    changes=[BalanceChange(a.pk, 1, "10700.00", TWO_DAYS_AGO,
                           movement=MovementChange("internal_out", "500.00", counter_account_id=b.pk))],
    submission_key=uuid4(), clock=lambda: NOW,
)
history_html = client.get(path(a)).content.decode()
assert "Transfer (giden)" in history_html and "USD 500.00" in history_html
assert "<b>Yedek</b>" not in history_html and "&lt;b&gt;Yedek&lt;/b&gt;" in history_html
tbody = re.search(r"<tbody>(.*?)</tbody>", history_html, re.S)[1]
assert tbody.count("<tr") == 2  # opening + transfer update; no separate movement row
''')


def test_holding_same_date_set_correction_withdraws_movement(run_django, migrated_prototype):
    run_django(SETUP + r'''
open_clock = lambda: NOW - timedelta(days=2)
gold = create_savings_account(
    owner, name="Altın", unit="gold", opening_balance="1.0",
    submission_key=uuid4(), clock=open_clock,
).account
gram = get_or_create_asset(owner, **GRAM)
t1 = NOW - timedelta(hours=3)
t2 = NOW - timedelta(hours=2)
t3 = NOW - timedelta(hours=1)

# Initial holding update on YESTERDAY with a contribution movement.
first = record_balance_update(
    owner,
    changes=[BalanceChange(
        gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gram.pk, "2.0", "set"),),
        movement=MovementChange("contribution", "1.0"),
    )],
    submission_key=uuid4(), clock=lambda: t1,
)
m1 = first.movements[0]
assert m1.withdrawn_at is None
assert net_contributions(owner, start=TWO_DAYS_AGO, end=TODAY) is None

# Same-date set-mode correction with a reason and replacement movement withdraws m1.
second = record_balance_update(
    owner,
    changes=[BalanceChange(
        gold.pk, 2, None, YESTERDAY, "gram düzeltme", (HoldingChange(gram.pk, "2.5", "set"),),
        movement=MovementChange("contribution", "1.5"),
    )],
    submission_key=uuid4(), clock=lambda: t2,
)
m1.refresh_from_db()
m2 = second.movements[0]
assert m1.withdrawn_at == t2 and m2.withdrawn_at is None

rows = account_history(owner, gold.pk)
holding_rows = [r for r in rows if r["kind_label"] == "Varlık"]
assert len(holding_rows) == 3  # opening + initial YESTERDAY + corrected YESTERDAY
by_value = {r["value"]: r for r in holding_rows}
assert by_value["1 Gram altın"]["movement"] is None
assert by_value["2 Gram altın"]["superseded"] is True
assert by_value["2 Gram altın"]["movement"] == {
    "kind": "contribution", "kind_label": "Katkı", "amount": "1 Gram altın",
    "counter_account": None, "withdrawn": True,
}
assert by_value["2.5 Gram altın"]["superseded"] is False
assert by_value["2.5 Gram altın"]["movement"] == {
    "kind": "contribution", "kind_label": "Katkı", "amount": "1.5 Gram altın",
    "counter_account": None, "withdrawn": False,
}

# Same-date set-mode correction without a movement withdraws m2 and keeps m1's withdrawn_at.
record_balance_update(
    owner,
    changes=[BalanceChange(
        gold.pk, 3, None, YESTERDAY, "hareket kaldırıldı", (HoldingChange(gram.pk, "2.25", "set"),),
    )],
    submission_key=uuid4(), clock=lambda: t3,
)
m1.refresh_from_db()
m2.refresh_from_db()
assert m1.withdrawn_at == t2 and m2.withdrawn_at == t3
assert net_contributions(owner, start=TWO_DAYS_AGO, end=TODAY) == 0
''')


def test_holding_same_date_add_mode_keeps_earlier_movements_active(run_django, migrated_prototype):
    run_django(SETUP + r'''
open_clock = lambda: NOW - timedelta(days=2)
eur = create_savings_account(
    owner, name="Euro", unit="EUR", opening_balance="100.00",
    submission_key=uuid4(), clock=open_clock,
).account
eur_asset = get_or_create_asset(owner, kind="currency", currency="EUR")
t1 = NOW - timedelta(hours=3)
t2 = NOW - timedelta(hours=2)
t3 = NOW - timedelta(hours=1)

# First same-day add-mode holding change with a contribution movement.
first = record_balance_update(
    owner,
    changes=[BalanceChange(
        eur.pk, 1, None, YESTERDAY, "", (HoldingChange(eur_asset.pk, "50.00", "add"),),
        movement=MovementChange("contribution", "50.00"),
    )],
    submission_key=uuid4(), clock=lambda: t1,
)
# Second same-day add-mode holding change with another contribution movement must NOT withdraw m1.
second = record_balance_update(
    owner,
    changes=[BalanceChange(
        eur.pk, 2, None, YESTERDAY, "", (HoldingChange(eur_asset.pk, "25.00", "add"),),
        movement=MovementChange("contribution", "25.00"),
    )],
    submission_key=uuid4(), clock=lambda: t2,
)
m1, m2 = first.movements[0], second.movements[0]
m1.refresh_from_db()
m2.refresh_from_db()
assert m1.withdrawn_at is None and m2.withdrawn_at is None
assert net_contributions(owner, start=TWO_DAYS_AGO, end=TODAY) is None

rows = account_history(owner, eur.pk)
by_value = {r["value"]: r for r in rows}
assert by_value["150 EUR"]["superseded"] is True
assert by_value["150 EUR"]["movement"] == {
    "kind": "contribution", "kind_label": "Katkı", "amount": "50 EUR",
    "counter_account": None, "withdrawn": False,
}
assert by_value["175 EUR"]["superseded"] is False
assert by_value["175 EUR"]["movement"] == {
    "kind": "contribution", "kind_label": "Katkı", "amount": "25 EUR",
    "counter_account": None, "withdrawn": False,
}

# A third same-day add-mode change without a movement keeps both m1 and m2 active (net_contributions stays None).
record_balance_update(
    owner,
    changes=[BalanceChange(
        eur.pk, 3, None, YESTERDAY, "", (HoldingChange(eur_asset.pk, "10.00", "add"),),
    )],
    submission_key=uuid4(), clock=lambda: t3,
)
m1.refresh_from_db()
m2.refresh_from_db()
assert m1.withdrawn_at is None and m2.withdrawn_at is None
assert net_contributions(owner, start=TWO_DAYS_AGO, end=TODAY) is None
''')
