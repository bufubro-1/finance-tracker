"""TASK-004A2 + TASK-044: single-unit accounts, owned assets, exact holding quantities and update form (SQLite).

PostgreSQL-only guarantees are in tests/postgres. Each scenario runs in its own interpreter.
"""

SETUP = r'''
import re, secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import connection, transaction, IntegrityError
from django.test import Client
from django.test.utils import setup_test_environment
from finance_tracker.finance_rules import local_date
from finance_tracker.django_app.models import (
    Account, Asset, BalanceObservation, HoldingObservation, UpdateBatch, UserSettings)
from finance_tracker.django_app.services import (
    BalanceChange, CreationError, HoldingChange, UpdateError, create_savings_account,
    get_or_create_asset, record_account_update, record_balance_update, recorded_accounts)
setup_test_environment()
User = get_user_model()
owner = User.objects.create_user("owner@example.invalid", secrets.token_urlsafe(24))
other = User.objects.create_user("other@example.invalid", secrets.token_urlsafe(24))
NOW = datetime.now(timezone.utc)
TODAY = local_date(NOW, "Europe/Istanbul")
YESTERDAY = TODAY - timedelta(days=1)
GRAM = {"kind": "gold", "unit": "gram"}
clock = lambda: NOW
def account(who=owner, name="A", amount="10.00", unit="USD", **extra):
    return create_savings_account(who, name=name, unit=unit, opening_balance=amount,
                                  submission_key=uuid4(), clock=clock, **extra).account
def fresh(acc):
    return Account.objects.get(pk=acc.pk)
def update(acc, holdings=(), amount=None, day=None, reason="", key=None, version=None, who=owner):
    return record_account_update(who, account_id=acc.pk,
        expected_version=fresh(acc).version if version is None else version,
        effective_date=day or TODAY, submission_key=key or uuid4(), amount=amount, reason=reason, holdings=holdings, clock=clock)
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
            HoldingObservation.objects.count(), Asset.objects.count())
'''

WEB = SETUP + r'''
clock = lambda: datetime.now(timezone.utc)
client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
client.force_login(owner)
def path(acc):
    return f"/accounts/{acc.pk}/"
def rename_path(acc):
    return f"/accounts/{acc.pk}/ad/"
def page_tokens(acc):
    response = client.get(path(acc))
    assert response.status_code == 200
    html = response.content.decode()
    return {name: re.search(rf'name="{name}" value="([^"]+)"', html)[1]
            for name in ("csrfmiddlewaretoken", "expected_version")}, html
'''


def test_open_holding_makes_the_total_incomplete_until_closed(run_django, migrated_prototype):
    run_django(SETUP + r'''
usd = account(name="Cash", amount="10.00", unit="USD")
view = recorded_accounts(owner, clock=clock)
assert view["total_complete"] and view["cash_complete"] and view["unpriced_holdings"] == [] and view["chart"]["unknown"] == 0
gold = account(name="Gold", amount="1", unit="gold")
view = recorded_accounts(owner, clock=clock)
assert not view["total_complete"] and view["cash_complete"] and view["total_balance"] == "10.00"
assert view["unpriced_holdings"] == ["1 Gram altın"]
assert view["chart"]["unknown"] == 1 and [s["minor"] for s in view["chart"]["slices"]] == [1000]
assert "1 hesap için değer bilinmiyor" in view["chart_summary"]
gold_card = next(c for c in view["accounts"] if c["id"] == gold.pk)
assert gold_card["holdings"] == ["1 Gram altın"] and gold_card["unit_balance"] == "1 Gram altın"
update(gold, [(GRAM, "0")], reason="sold")
view = recorded_accounts(owner, clock=clock)
assert view["total_complete"] and view["cash_complete"] and view["unpriced_holdings"] == []
assert view["chart"]["unknown"] == 0
gold_card = next(c for c in view["accounts"] if c["id"] == gold.pk)
assert gold_card["holdings"] == [] and gold_card["unit_balance"] == "0 Gram altın"
assert HoldingObservation.objects.count() == 2  # history stays
# a later date wins over an older one; a backdated row does not reopen the position
update(gold, [(GRAM, "5")], day=YESTERDAY)
assert recorded_accounts(owner, clock=clock)["total_complete"]
prev_gold = next(c for c in recorded_accounts(owner, clock=lambda: NOW - timedelta(days=1))["accounts"] if c["id"] == gold.pk)
assert prev_gold["holdings"] == ["5 Gram altın"]
''')


def test_quantities_are_exact_and_stored_as_text_on_sqlite(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Gold", amount="0", unit="gold")
largest = "999999999999999999999999999999.99999999"
for day, value, shown in ((4, "12345678.12345678", "12345678.12345678"), (3, "0.10000001", "0.10000001"),
                          (2, largest, largest), (1, Decimal("1.50"), "1.5")):
    row = update(acc, [(GRAM, value)], day=TODAY - timedelta(days=day)).holdings[0]
    assert HoldingObservation.objects.get(pk=row.pk).quantity == Decimal(value)
    assert recorded_accounts(owner, clock=lambda: NOW - timedelta(days=day))["accounts"][0]["holdings"] == [shown + " Gram altın"]
with connection.cursor() as c:
    c.execute("select distinct typeof(quantity) from django_app_holdingobservation")
    assert c.fetchall() == [("text",)]
before = counts()
for bad in ("-1", "1e3", "NaN", "Infinity", "1,5", "", "1.123456789", "1.000000000", 1.5, True,
            "1000000000000000000000000000000", Decimal("-0.1"), None):
    rejects(lambda: update(acc, [(GRAM, bad)], reason="x"), code="invalid")
assert counts() == before
''')


def test_sqlite_column_text_never_uses_an_exponent(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Gold", amount="0", unit="gold")
for day, value, stored in ((4, "0.00000001", "0.00000001"), (3, Decimal("0.0000001"), "0.0000001"),
                           (2, Decimal("1E+2"), "100"), (1, Decimal("0E-8"), "0.00000000")):
    row = update(acc, [(GRAM, value)], day=TODAY - timedelta(days=day)).holdings[0]
    with connection.cursor() as c:
        c.execute("select quantity from django_app_holdingobservation where id = %s", [row.pk])
        assert c.fetchone()[0] == stored
    assert HoldingObservation.objects.get(pk=row.pk).quantity == Decimal(value)
''')


def test_asset_combinations_and_reporting_currency(run_django, migrated_prototype):
    run_django(SETUP + r'''
rejects(lambda: get_or_create_asset(owner, kind="gold", unit="gram"), code="not_found")  # no settings yet
account()
# DEC-048: coins and karats are refused by the service alongside unknown combinations.
for bad in ({"kind": "gold", "unit": "ceyrek"}, {"kind": "gold", "unit": "ceyrek", "karat": 22},
            {"kind": "gold", "unit": "yarim", "karat": 22}, {"kind": "gold", "unit": "tam", "karat": 24},
            {"kind": "gold", "unit": "tam", "karat": 21},
            {"kind": "gold", "unit": "gram", "karat": 22}, {"kind": "gold", "unit": "ons"},
            {"kind": "gold", "unit": "yarim", "karat": "22"}, {"kind": "currency", "currency": "GBP"},
            {"kind": "currency", "currency": "EUR", "karat": 22}, {"kind": "currency"}, {"kind": "stock"},
            {"kind": "gold", "unit": "ons", "karat": 22}, {"kind": "gold", "unit": "ceyrek", "karat": 22.0},
            {"kind": "gold", "unit": "gram", "karat": False}, {"kind": "gold", "unit": "ceyrek", "karat": False},
            {"kind": "gold", "unit": "ceyrek", "karat": True}):
    rejects(lambda a=bad: get_or_create_asset(owner, **a), code="invalid")
rejects(lambda: get_or_create_asset(owner, kind="currency", currency="USD"), text="nakit")
first = get_or_create_asset(owner, kind="gold", unit="gram")
assert get_or_create_asset(owner, kind="gold", unit="gram").pk == first.pk
assert first.label == "Gram altın"
try_asset = get_or_create_asset(owner, kind="currency", currency="TRY")
assert try_asset.label == "TRY"
# Legacy coin row still loads under the unchanged Asset DB check constraint, while invalid DB combos fail.
legacy = Asset.objects.create(owner=owner, kind="gold", currency="", unit="ceyrek", karat=22)
assert legacy.label == "çeyrek altın (22 ayar)"
for fields in ({"kind": "gold", "unit": "ceyrek"}, {"kind": "currency", "currency": "EUR", "unit": "gram"},
               {"kind": "gold", "unit": "gram", "karat": 22}, {"kind": "gold", "unit": "ceyrek", "karat": 22}):
    try:
        with transaction.atomic():
            Asset.objects.create(owner=owner, **fields)
    except IntegrityError:
        pass
    else:
        raise AssertionError(f"accepted {fields}")
# an asset created before the reporting currency matched it is still refused as a holding
eur_acc = account(name="Euro", amount="10.00", unit="EUR")
euro = Asset.objects.get(owner=owner, kind="currency", currency="EUR")
UserSettings.objects.filter(owner=owner).update(reporting_currency="EUR")
rejects(lambda: record_balance_update(owner, changes=[BalanceChange(eur_acc.pk, eur_acc.version, None, TODAY, "",
        (HoldingChange(euro.pk, "1"),))], submission_key=uuid4()), text="nakit")
''')


def test_mixed_cash_and_holdings_refused_and_multi_account_atomic(run_django, migrated_prototype):
    run_django(SETUP + r'''
usd = account(name="USD", amount="10.00", unit="USD")
gold = account(name="Gold", amount="1", unit="gold")
eur = account(name="EUR", amount="2", unit="EUR")
gold_asset = Asset.objects.get(owner=owner, kind="gold", unit="gram", karat=0)
eur_asset = Asset.objects.get(owner=owner, kind="currency", currency="EUR")
before = counts()
# DEC-048: mixing cash and holdings or foreign assets in one account is refused without writing.
rejects(lambda: update(usd, [(GRAM, "1")], amount="5", day=YESTERDAY))
rejects(lambda: update(gold, [(GRAM, "2")], amount="5", day=YESTERDAY))
rejects(lambda: update(gold, [(GRAM, "1"), ({"kind": "currency", "currency": "EUR"}, "2")], day=YESTERDAY))
rejects(lambda: update(gold, [(GRAM, "1"), (GRAM, "2")], day=YESTERDAY), text="yalnızca bir kez")
rejects(lambda: update(usd, []), text="en az bir varlık")
rejects(lambda: update(usd, amount="5"), code="reason_required")  # opening is dated today
rejects(lambda: update(gold, [(GRAM, "2")], version=9, day=YESTERDAY), code="stale")
rejects(lambda: update(gold, [(GRAM, "2")], day=TODAY + timedelta(days=1)), text="gelecekte")
assert counts() == before and fresh(usd).version == 1 and fresh(gold).version == 1
# Separate single-unit accounts update atomically in one batch.
result = record_balance_update(
    owner,
    changes=[
        BalanceChange(usd.pk, 1, "7", YESTERDAY),
        BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "2"),)),
        BalanceChange(eur.pk, 1, None, YESTERDAY, "", (HoldingChange(eur_asset.pk, "3.5"),)),
    ],
    submission_key=uuid4(), clock=clock,
)
assert [o.cash_minor for o in result.observations] == [700] and len(result.holdings) == 2
assert {h.batch_id for h in result.holdings} == {result.observations[0].batch_id}
assert fresh(usd).version == fresh(gold).version == fresh(eur).version == 2
assert {h.effective_date for h in result.holdings} == {YESTERDAY}
''')


def test_correction_keeps_the_original_and_needs_a_reason(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Gold", amount="1", unit="gold")
first = update(acc, [(GRAM, "2")], day=YESTERDAY).holdings[0]
rejects(lambda: update(acc, [(GRAM, "3")], day=YESTERDAY), code="reason_required")
second = update(acc, [(GRAM, "3")], day=YESTERDAY, reason="  typo  ").holdings[0]
assert second.supersedes_id == first.pk and second.reason == "typo"
assert HoldingObservation.objects.get(pk=first.pk).quantity == 2
assert recorded_accounts(owner, clock=lambda: NOW - timedelta(days=1))["accounts"][0]["holdings"] == ["3 Gram altın"]
''')


def test_correction_wins_even_when_its_clock_is_earlier(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Gold", amount="1", unit="gold")
update(acc, [(GRAM, "2")], day=YESTERDAY)
clock = lambda: NOW - timedelta(hours=1)  # recorded before the row it supersedes: only the chain tip counts
update(acc, [(GRAM, "3")], day=YESTERDAY, reason="fix")
assert recorded_accounts(owner, clock=lambda: NOW - timedelta(days=1))["accounts"][0]["holdings"] == ["3 Gram altın"]
''')


def test_replay_and_key_conflict(run_django, migrated_prototype):
    run_django(SETUP + r'''
usd = account(name="USD", amount="10.00", unit="USD")
gold = account(name="Gold", amount="1", unit="gold")
eur = account(name="EUR", amount="1", unit="EUR")
gold_asset = Asset.objects.get(owner=owner, kind="gold", unit="gram", karat=0)
eur_asset = Asset.objects.get(owner=owner, kind="currency", currency="EUR")
key = uuid4()
first = record_balance_update(
    owner,
    changes=[
        BalanceChange(usd.pk, 1, "4", YESTERDAY),
        BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "1.5"),)),
        BalanceChange(eur.pk, 1, None, YESTERDAY, "", (HoldingChange(eur_asset.pk, "2"),)),
    ],
    submission_key=key, clock=clock,
)
again = record_balance_update(
    owner,
    changes=[
        BalanceChange(eur.pk, 1, None, YESTERDAY, "", (HoldingChange(eur_asset.pk, "2.00"),)),
        BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "1.50"),)),
        BalanceChange(usd.pk, 1, "4.00", YESTERDAY),
    ],
    submission_key=key, clock=clock,
)
assert not again.created and again.batch.pk == first.batch.pk
assert sorted(h.pk for h in again.holdings) == sorted(h.pk for h in first.holdings)
assert [o.pk for o in again.observations] == [o.pk for o in first.observations]
assets = Asset.objects.count()
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(usd.pk, 1, "4", YESTERDAY),
             BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "1.6"),))],
    submission_key=key, clock=clock,
), code="key_conflict")
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "1.5"),))],
    submission_key=key, clock=clock,
), code="key_conflict")
assert Asset.objects.count() == assets and fresh(usd).version == 2
# a cash-only submission keeps the TASK-003 fingerprint shape, so stored keys still replay
import hashlib, json
key = uuid4()
batch = update(usd, amount="9", day=TODAY - timedelta(days=2), key=key).batch
old = {"kind": "balance_update", "items": [[usd.pk, 2, 900, (TODAY - timedelta(days=2)).isoformat(), ""]]}
assert batch.fingerprint == hashlib.sha256(json.dumps(old, separators=(",", ":")).encode()).hexdigest()
''')


def test_foreign_and_missing_ids_look_the_same(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Mine", amount="1", unit="gold")
theirs = account(other, name="B", amount="1", unit="gold")
their_asset = Asset.objects.get(owner=other, kind="gold", unit="gram", karat=0)
mine = Asset.objects.get(owner=owner, kind="gold", unit="gram", karat=0)
before = counts()
def attempt(account_id, asset_id):
    return rejects(lambda: record_balance_update(owner, changes=[BalanceChange(
        account_id, 1, None, YESTERDAY, "", (HoldingChange(asset_id, "2"),))], submission_key=uuid4(), clock=clock))
errors = [attempt(acc.pk, their_asset.pk), attempt(acc.pk, 10**9), attempt(theirs.pk, mine.pk)]
assert len({(e.code, str(e)) for e in errors}) == 1 and errors[0].code == "not_found"
rejects(lambda: update(theirs, [({"kind": "currency", "currency": "TRY"}, "1")], day=YESTERDAY, version=1), code="not_found")
assert counts() == before  # no orphan TRY asset
assert recorded_accounts(owner, clock=clock)["accounts"][0]["holdings"] == ["1 Gram altın"]
''')


def test_account_kind_is_part_of_the_creation_intent(run_django, migrated_prototype):
    run_django(SETUP + r'''
key = uuid4()
args = dict(name="Invest", unit="USD", opening_balance="1", submission_key=key, clock=clock)
made = create_savings_account(owner, kind="investment", **args)
assert made.account.kind == "investment"
assert not create_savings_account(owner, kind="investment", **args).created
rejects(lambda: create_savings_account(owner, **args), CreationError, text="farklı bilgilerle")
assert account(name="Plain").kind == "savings"
rejects(lambda: create_savings_account(owner, kind="loan", **dict(args, name="L", submission_key=uuid4(), clock=clock)),
        CreationError)
try:
    with transaction.atomic():
        Account.objects.filter(pk=made.account.pk).update(kind="loan")
except IntegrityError:
    pass
else:
    raise AssertionError("unknown kind persisted")
assert [c["kind_label"] for c in recorded_accounts(owner, clock=clock)["accounts"]] == ["Yatırım", "Birikim"]
''')


def test_database_checks_on_holding_rows(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Gold", amount="1", unit="gold")
row = HoldingObservation.objects.get(account=acc)
base = dict(owner=owner, account=acc, asset_id=row.asset_id, batch_id=row.batch_id, recorded_at=NOW)
for name, fields in (
    ("holding_quantity_nonnegative", dict(quantity=Decimal("-1"), effective_date=YESTERDAY)),
    ("UNIQUE", dict(quantity=1, effective_date=TODAY)),
    ("holding_correction_reason", dict(quantity=1, effective_date=TODAY, supersedes=row)),
):
    try:
        with transaction.atomic():
            HoldingObservation.objects.create(**base, **fields)
    except IntegrityError as error:
        assert name in str(error), (name, str(error))
    else:
        raise AssertionError(name)
''')


def test_account_detail_page_has_no_balance_form_and_post_writes_nothing(run_django, migrated_prototype):
    run_django(WEB + r'''
create_tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', client.get("/accounts/create/").content.decode())[1]
assert client.post("/accounts/create/", {"name": "Invest", "kind": "investment", "unit": "USD",
    "opening_balance": "10", "submission_key": str(uuid4()), "csrfmiddlewaretoken": create_tok}).status_code == 302
create_tok2 = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', client.get("/accounts/create/").content.decode())[1]
assert client.post("/accounts/create/", {"name": "Altınım", "kind": "savings", "unit": "gold",
    "opening_balance": "1.25", "submission_key": str(uuid4()), "csrfmiddlewaretoken": create_tok2}).status_code == 302
create_tok3 = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', client.get("/accounts/create/").content.decode())[1]
assert client.post("/accounts/create/", {"name": "Euro", "kind": "savings", "unit": "EUR",
    "opening_balance": "3", "submission_key": str(uuid4()), "csrfmiddlewaretoken": create_tok3}).status_code == 302
acc = Account.objects.get(name="Invest")
gold = Account.objects.get(name="Altınım")
assert acc.kind == "investment"
response = client.get(path(gold))
assert "no-store" in response["Cache-Control"]
html = response.content.decode()
assert "Birim: Gram altın" in html and "1.25 Gram altın" in html and "(USD)" not in html
for removed in ("Yeni bakiye", "Güncellemeyi kaydet", "· Güncelle", "Hesabı güncelle",
                'name="balance"', 'name="effective_date"', 'name="reason"',
                "holdings.js", "current-holdings", "data-holding-row", "add-holding",
                'name="asset_1"', 'name="karat_1"', 'name="mode_1"', 'name="quantity_1"', 'name="cash"'):
    assert removed not in html, removed
tokens, _ = page_tokens(gold)
before = counts()
post_res = client.post(path(gold), {
    **tokens, "effective_date": YESTERDAY.isoformat(), "balance": "2.5",
    "reason": "", "submission_key": str(uuid4()),
})
assert post_res.status_code == 200
assert counts() == before and fresh(gold).version == 1
assert client.get(f"/accounts/{gold.pk}/guncelle/").status_code == 404
assert not BalanceObservation.objects.filter(account=gold).exists()
page = client.get("/accounts/").content.decode()
unpriced_line = "Fiyatı girilmemiş varlıklar: 3 EUR, 1.25 Gram altın — fiyat girilince toplama eklenecek."
for text in ("Hesap ayrıntıları", "1.25 Gram altın", "3 EUR", "Yatırım",
             "Toplam kayıtlı nakit:", "USD 10.00", unpriced_line):
    assert text in page, text
assert ">Güncelle<" not in page
dashboard = client.get("/")
dash_html = dashboard.content.decode()
assert not dashboard.context["total_complete"] and dashboard.context["cash_complete"]
assert unpriced_line in dash_html and "holdings.js" not in dash_html
# Service-level cash update is reflected on /accounts/ as "Nakit bakiyesi".
update(acc, amount="12.50", reason="fix")
page = client.get("/accounts/").content.decode()
assert "12.50" in page and "Nakit bakiyesi" in page
''')


def test_account_detail_post_is_refused_and_writes_nothing(run_django, migrated_prototype):
    run_django(WEB + r'''
acc = account(name="USD", amount="10.00", unit="USD")
gold = account(name="Gold", amount="1", unit="gold")
before = counts()
tomorrow = (TODAY + timedelta(days=1)).isoformat()
for target, payload in (
    (acc, {"balance": "12.00", "effective_date": YESTERDAY.isoformat(), "reason": ""}),
    (acc, {"balance": "", "effective_date": TODAY.isoformat(), "reason": ""}),
    (acc, {"balance": "1,5", "effective_date": TODAY.isoformat(), "reason": "x"}),
    (acc, {"balance": "1", "effective_date": tomorrow, "reason": "x"}),
    (gold, {"balance": "2.5", "effective_date": YESTERDAY.isoformat(), "reason": ""}),
    (gold, {"balance": "-1", "effective_date": TODAY.isoformat(), "reason": "x"}),
):
    tokens, _ = page_tokens(target)
    response = client.post(path(target), {**tokens, **payload, "submission_key": str(uuid4())})
    assert response.status_code == 200, payload
    assert "no-store" in response["Cache-Control"]
assert counts() == before and fresh(acc).version == 1 and fresh(gold).version == 1
''')


def test_stale_rename_form_reopens_with_a_fresh_get(run_django, migrated_prototype):
    run_django(WEB + r'''
acc = account()
first_tokens, _ = page_tokens(acc)
stale_tokens, _ = page_tokens(acc)
assert client.post(rename_path(acc), {**first_tokens, "name": "RenamedFirst"}).status_code == 302
link = f'href="{path(acc)}">Formu güncel bilgilerle yeniden aç'
response = client.post(rename_path(acc), {**stale_tokens, "name": "StaleRename"})
html = response.content.decode()
assert response.status_code == 200 and "değişti" in html and link in html
# the version is not bumped behind the user's back
assert str(response.context["rename_form"]["expected_version"].value()) == stale_tokens["expected_version"]
again_tokens, _ = page_tokens(acc)
assert again_tokens["expected_version"] == "2"
assert client.post(rename_path(acc), {**again_tokens, "name": "RenamedSecond"}).status_code == 302
assert fresh(acc).version == 3
''')


def test_account_detail_is_owner_scoped_and_csrf_protected(run_django, migrated_prototype):
    run_django(WEB + r'''
acc, theirs = account(), account(other, "Their private account")
tokens, _ = page_tokens(acc)
assert client.get(path(theirs)).status_code == 404
assert client.post(path(theirs), {**tokens, "amount": "1", "direction": "add", "submission_key": str(uuid4())}).status_code == 404
assert client.post(path(acc), {**tokens, "balance": "1"}).status_code == 200
assert client.get("/accounts/999999/guncelle/").status_code == 404
assert client.get("/accounts/999999/").status_code == 404
assert client.post(path(acc), {"balance": "1", "csrfmiddlewaretoken": ""}).status_code == 403
assert client.put(path(acc), HTTP_X_CSRFTOKEN=tokens["csrfmiddlewaretoken"]).status_code == 405
assert Client(HTTP_HOST="127.0.0.1").get(path(acc)).url.startswith("/login/")
owner.is_staff = True
owner.save()
assert client.get(path(acc)).status_code == 403
assert BalanceObservation.objects.count() == 2
''')


def test_account_detail_post_rejects_removed_holding_and_karat_fields(run_django, migrated_prototype):
    run_django(WEB + r'''
acc = account(name="Gold", amount="1", unit="gold")
tokens, _ = page_tokens(acc)
before = counts()
response = client.post(path(acc), {
    **tokens, "effective_date": YESTERDAY.isoformat(), "balance": "2.5",
    "submission_key": str(uuid4()),
    "asset_1": "currency:TRY", "karat_1": "22", "mode_1": "add", "quantity_1": "100",
    "asset_2": "gold:ceyrek", "karat_2": "18", "quantity_2": "3", "cash": "999.00",
})
assert response.status_code == 200
assert counts() == before and fresh(acc).version == 1
assert not Asset.objects.filter(owner=owner, currency="TRY").exists()
assert not Asset.objects.filter(owner=owner, unit="ceyrek").exists()
assert not BalanceObservation.objects.filter(account=acc).exists()
assert HoldingObservation.objects.get(account=acc, effective_date=TODAY).quantity == Decimal("1")
''')


def test_unpriced_holdings_summed_across_active_accounts_with_exact_decimal(run_django, migrated_prototype):
    run_django(WEB + r'''
account(name="A", amount="70.00", unit="USD")
account(name="B", amount="50.00", unit="USD")
account(name="TL1", amount="60", unit="TRY")
account(name="TL2", amount="40", unit="TRY")
g1 = account(name="G1", amount="0.75", unit="gold")
g2 = account(name="G2", amount="1.25", unit="gold")
view = recorded_accounts(owner, clock=clock)
assert view["total_balance"] == "120.00" and view["cash_complete"] and not view["total_complete"]
assert view["unpriced_holdings"] == ["100 TRY", "2 Gram altın"]
page = client.get("/accounts/").content.decode()
assert "Toplam kayıtlı nakit: <strong>USD 120.00</strong>" in page
assert "Fiyatı girilmemiş varlıklar: 100 TRY, 2 Gram altın — fiyat girilince toplama eklenecek." in page
# Exact Decimal summation does not lose precision beyond the default 28-digit Decimal context.
huge = "999999999999999999999999999999.99999999"
update(g1, [(GRAM, huge)], day=TODAY, reason="max")
update(g2, [(GRAM, huge)], day=TODAY, reason="max")
assert "1999999999999999999999999999999.99999998 Gram altın" in recorded_accounts(owner, clock=clock)["unpriced_holdings"]
# Missing cash balance keeps cash_complete False while still listing unpriced holdings.
Account.objects.create(owner=owner, name="NoCash", normalized_name="nocash", unit="USD", created_at=NOW)
incomplete = recorded_accounts(owner, clock=clock)
assert not incomplete["cash_complete"] and not incomplete["total_complete"]
assert "100 TRY" in incomplete["unpriced_holdings"]
incomplete_page = client.get("/accounts/").content.decode()
assert "Kayıtlı nakit bakiyesi eksik." in incomplete_page and "Fiyatı girilmemiş varlıklar:" in incomplete_page
''')


def test_holding_add_mode_sums_supersedes_replays_and_refuses_backdated_add(run_django, migrated_prototype):
    run_django(SETUP + r'''
from finance_tracker.django_app.services import account_history
TRY = {"kind": "currency", "currency": "TRY"}
TWO_DAYS_AGO = TODAY - timedelta(days=2)
# Opening dated two days ago so YESTERDAY / TODAY add operations build sequentially.
old_clock = lambda: NOW - timedelta(days=2)
acc = create_savings_account(owner, name="TL kasa", unit="TRY", opening_balance="0",
                             submission_key=uuid4(), clock=old_clock).account
gold = create_savings_account(owner, name="Altın kasa", unit="gold", opening_balance="1.5",
                              submission_key=uuid4(), clock=old_clock).account

# Add sums onto prior observation (0 + 212 = 212).
first = update(acc, [(TRY, "212", "add")], day=YESTERDAY)
assert first.holdings[0].quantity == Decimal("212") and first.holdings[0].reason == ""
tl_card = next(c for c in recorded_accounts(owner, clock=clock)["accounts"] if c["id"] == acc.pk)
assert tl_card["holdings"] == ["212 TRY"]

# Add on a newer date sums onto the latest prior observation (212 + 2321 = 2533).
k1 = uuid4()
second = update(acc, [(TRY, "2321", "add")], day=TODAY, key=k1)
assert second.holdings[0].quantity == Decimal("2533") and second.holdings[0].supersedes_id is None
tl_card = next(c for c in recorded_accounts(owner, clock=clock)["accounts"] if c["id"] == acc.pk)
assert tl_card["holdings"] == ["2533 TRY"]

# Add on the same date supersedes with the automatic reason when no user reason is given.
third = update(acc, [(TRY, "47", "add")], day=TODAY)
assert third.holdings[0].quantity == Decimal("2580")
assert third.holdings[0].supersedes_id == second.holdings[0].pk
assert third.holdings[0].reason == "Ekleme (+47 TRY)"

# Add on the same date keeps the user's own reason when provided.
fourth = update(acc, [(TRY, "20", "add")], day=TODAY, reason="  ek ödeme  ")
assert fourth.holdings[0].quantity == Decimal("2600")
assert fourth.holdings[0].supersedes_id == third.holdings[0].pk
assert fourth.holdings[0].reason == "ek ödeme"

# History shows both the resulting totals and the automatic/custom reasons.
history = account_history(owner, acc.pk)
assert any(r["value"] == "2580 TRY" and r["reason"] == "Ekleme (+47 TRY)" for r in history)
assert any(r["value"] == "2600 TRY" and r["reason"] == "ek ödeme" for r in history)

# Replay of an earlier add (even after later writes bumped version) is idempotent and does not double-add.
before = counts()
replayed = update(acc, [(TRY, "2321.00", "add")], day=TODAY, key=k1, version=2)
assert not replayed.created and replayed.batch.pk == second.batch.pk
assert replayed.holdings[0].quantity == Decimal("2533")
assert counts() == before
# Same submission key with "set" instead of "add" conflicts (mode is part of the intent fingerprint).
rejects(lambda: update(acc, [(TRY, "2321", "set")], day=TODAY, key=k1, version=2), code="key_conflict")

# Add is refused when an active observation exists on a later date, writing nothing.
before = counts()
version_before = fresh(acc).version
rejects(lambda: update(acc, [(TRY, "10", "add")], day=YESTERDAY), code="invalid", text="Yeni toplam")
rejects(lambda: update(acc, [(TRY, "10", "add")], day=TWO_DAYS_AGO), code="invalid", text="Yeni toplam")
assert counts() == before and fresh(acc).version == version_before

# Set mode behaves unchanged (replaces total on that date; requires reason if superseding).
rejects(lambda: update(acc, [(TRY, "500", "set")], day=TODAY), code="reason_required")
replaced = update(acc, [(TRY, "500", "set")], day=TODAY, reason="sayım")
assert replaced.holdings[0].quantity == Decimal("500") and replaced.holdings[0].reason == "sayım"

# Multi-account atomic submission with add on TRY and set on gold.
try_asset = Asset.objects.get(owner=owner, kind="currency", currency="TRY")
gram_asset = Asset.objects.get(owner=owner, kind="gold", unit="gram", karat=0)
mixed = record_balance_update(
    owner,
    changes=[
        BalanceChange(acc.pk, fresh(acc).version, None, TODAY, "", (HoldingChange(try_asset.pk, "25", "add"),)),
        BalanceChange(gold.pk, fresh(gold).version, None, TODAY, "", (HoldingChange(gram_asset.pk, "10", "set"),)),
    ],
    submission_key=uuid4(), clock=clock,
)
by_label = {h.asset.label: h for h in mixed.holdings}
assert by_label["TRY"].quantity == Decimal("525") and by_label["TRY"].reason == "Ekleme (+25 TRY)"
assert by_label["Gram altın"].quantity == Decimal("10") and by_label["Gram altın"].reason == ""

# Add that overflows MAX_QUANTITY on gold (or MAX_MINOR on currency) is refused atomically without writing.
big = "999999999999999999999999999999.99999999"
update(gold, [(GRAM, big, "set")], day=TODAY, reason="max")
before = counts()
rejects(lambda: update(gold, [(GRAM, "1", "add")], day=TODAY), code="invalid", text="sınır")
assert counts() == before
''')


def test_web_account_detail_has_no_balance_or_add_mode_form_and_post_writes_nothing(run_django, migrated_prototype):
    run_django(WEB + r'''
acc = account(name="TL kasa", amount="212", unit="TRY")
tokens, get_html = page_tokens(acc)
assert "current-holdings" not in get_html
assert "Üstüne ekle" not in get_html and "Yeni toplam" not in get_html and 'name="mode_1"' not in get_html
assert "Yeni bakiye" not in get_html and 'name="balance"' not in get_html and "Güncellemeyi kaydet" not in get_html
assert "212 TRY" in get_html and "Birim: TL" in get_html

# POSTing an old balance payload (with or without forged mode_1="add") writes nothing.
before = counts()
res = client.post(path(acc), {
    **tokens, "effective_date": TODAY.isoformat(), "balance": "2533",
    "reason": "yeni sayım", "submission_key": str(uuid4()), "mode_1": "add",
})
assert res.status_code == 200
assert counts() == before and fresh(acc).version == 1
accounts_html = client.get("/accounts/").content.decode()
assert "212 TRY" in accounts_html and "2533 TRY" not in accounts_html
''')
