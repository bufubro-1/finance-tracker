"""TASK-004A2: account kinds, owned assets, exact holding quantities and the update form (SQLite).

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
TODAY = NOW.date()
YESTERDAY = TODAY - timedelta(days=1)
GRAM = {"kind": "gold", "unit": "gram"}
clock = lambda: NOW
def account(who=owner, name="A", amount="10.00", **extra):
    return create_savings_account(who, name=name, currency="USD", opening_balance=amount,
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
    return f"/accounts/{acc.pk}/guncelle/"
def form_data(acc, **overrides):
    response = client.get(path(acc))
    assert response.status_code == 200
    html = response.content.decode()
    data = {name: re.search(rf'name="{name}" value="([^"]+)"', html)[1]
            for name in ("csrfmiddlewaretoken", "submission_key", "expected_version", "effective_date")}
    data.update({f"karat_{n}": "22" for n in range(1, 6)})
    data.update(overrides)
    return data
'''


def test_open_holding_makes_the_total_incomplete_until_closed(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account()
view = recorded_accounts(owner, clock=clock)
assert view["total_complete"] and view["chart"]["unknown"] == 0
result = update(acc, [(GRAM, "1")])
assert result.created and not result.observations and len(result.holdings) == 1
view = recorded_accounts(owner, clock=clock)
assert not view["total_complete"] and view["total_balance"] == "10.00"
assert view["chart"]["unknown"] == 1 and [s["minor"] for s in view["chart"]["slices"]] == [1000]
assert "1 hesap için değer bilinmiyor" in view["chart_summary"]
assert view["accounts"][0]["holdings"] == ["1 gr altın"]
update(acc, [(GRAM, "0")], reason="sold")
view = recorded_accounts(owner, clock=clock)
assert view["total_complete"] and view["chart"]["unknown"] == 0 and view["accounts"][0]["holdings"] == []
assert HoldingObservation.objects.count() == 2  # history stays
# a later date wins over an older one; a backdated row does not reopen the position
update(acc, [(GRAM, "5")], day=YESTERDAY)
assert recorded_accounts(owner, clock=clock)["total_complete"]
assert recorded_accounts(owner, clock=lambda: NOW - timedelta(days=1))["accounts"][0]["holdings"] == ["5 gr altın"]
''')


def test_quantities_are_exact_and_stored_as_text_on_sqlite(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account()
largest = "999999999999999999999999999999.99999999"
for day, value, shown in ((3, "12345678.12345678", "12345678.12345678"), (2, "0.10000001", "0.10000001"),
                          (1, largest, largest), (0, Decimal("1.50"), "1.5")):
    row = update(acc, [(GRAM, value)], day=TODAY - timedelta(days=day)).holdings[0]
    assert HoldingObservation.objects.get(pk=row.pk).quantity == Decimal(value)
    assert recorded_accounts(owner, clock=lambda: NOW - timedelta(days=day))["accounts"][0]["holdings"] == [shown + " gr altın"]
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
acc = account()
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
for bad in ({"kind": "gold", "unit": "ceyrek"}, {"kind": "gold", "unit": "tam", "karat": 21},
            {"kind": "gold", "unit": "gram", "karat": 22}, {"kind": "gold", "unit": "ons"},
            {"kind": "gold", "unit": "yarim", "karat": "22"}, {"kind": "currency", "currency": "GBP"},
            {"kind": "currency", "currency": "EUR", "karat": 22}, {"kind": "currency"}, {"kind": "stock"},
            {"kind": "gold", "unit": "ons", "karat": 22}, {"kind": "gold", "unit": "ceyrek", "karat": 22.0},
            {"kind": "gold", "unit": "gram", "karat": False}, {"kind": "gold", "unit": "ceyrek", "karat": False},
            {"kind": "gold", "unit": "ceyrek", "karat": True}):
    rejects(lambda: get_or_create_asset(owner, **bad), code="invalid")
rejects(lambda: get_or_create_asset(owner, kind="currency", currency="USD"), text="nakit")
first = get_or_create_asset(owner, kind="gold", unit="ceyrek", karat=22)
assert get_or_create_asset(owner, kind="gold", unit="ceyrek", karat=22).pk == first.pk
assert get_or_create_asset(owner, kind="gold", unit="ceyrek", karat=24).pk != first.pk
assert first.label == "çeyrek altın (22 ayar)"
get_or_create_asset(owner, kind="currency", currency="TRY")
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
euro = get_or_create_asset(owner, kind="currency", currency="EUR")
UserSettings.objects.filter(owner=owner).update(reporting_currency="EUR")
acc = Account.objects.get()
rejects(lambda: record_balance_update(owner, changes=[BalanceChange(acc.pk, acc.version, None, TODAY, "",
        (HoldingChange(euro.pk, "1"),))], submission_key=uuid4()), text="nakit")
''')


def test_cash_and_holdings_are_one_atomic_submission(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account()
before = counts()
# one bad item (quantity, duplicate asset, nothing at all, unreasoned correction, stale version): nothing, no orphan asset
rejects(lambda: update(acc, [(GRAM, "1"), ({"kind": "currency", "currency": "EUR"}, "-1")], amount="5"))
rejects(lambda: update(acc, [(GRAM, "1"), (GRAM, "2")], day=YESTERDAY), text="yalnızca bir kez")
rejects(lambda: update(acc, []), text="en az bir varlık")
rejects(lambda: update(acc, [(GRAM, "1")], amount="5"), code="reason_required")  # opening is dated today
rejects(lambda: update(acc, [(GRAM, "1")], amount="5", version=9, day=YESTERDAY), code="stale")
rejects(lambda: update(acc, [(GRAM, "1")], day=TODAY + timedelta(days=1)), text="gelecekte")
assert counts() == before and fresh(acc).version == 1
result = update(acc, [(GRAM, "2"), ({"kind": "currency", "currency": "EUR"}, "3.5")], amount="7", day=YESTERDAY)
assert [o.cash_minor for o in result.observations] == [700] and len(result.holdings) == 2
assert {h.batch_id for h in result.holdings} == {result.observations[0].batch_id} and fresh(acc).version == 2
assert {h.effective_date for h in result.holdings} == {YESTERDAY}
''')


def test_correction_keeps_the_original_and_needs_a_reason(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account()
first = update(acc, [(GRAM, "2")]).holdings[0]  # same date as the cash opening, but no holding chain yet
rejects(lambda: update(acc, [(GRAM, "3")]), code="reason_required")
second = update(acc, [(GRAM, "3")], reason="  typo  ").holdings[0]
assert second.supersedes_id == first.pk and second.reason == "typo"
assert HoldingObservation.objects.get(pk=first.pk).quantity == 2
assert recorded_accounts(owner, clock=clock)["accounts"][0]["holdings"] == ["3 gr altın"]
''')


def test_correction_wins_even_when_its_clock_is_earlier(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account()
update(acc, [(GRAM, "2")], day=YESTERDAY)
clock = lambda: NOW - timedelta(hours=1)  # recorded before the row it supersedes: only the chain tip counts
update(acc, [(GRAM, "3")], day=YESTERDAY, reason="fix")
assert recorded_accounts(owner, clock=lambda: NOW)["accounts"][0]["holdings"] == ["3 gr altın"]
''')


def test_replay_and_key_conflict(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account()
key = uuid4()
eur = {"kind": "currency", "currency": "EUR"}
first = update(acc, [(GRAM, "1.5"), (eur, "2")], amount="4", day=YESTERDAY, key=key)
again = update(acc, [(eur, "2.00"), (GRAM, "1.50")], amount="4.00", day=YESTERDAY, key=key, version=1)
assert not again.created and again.batch.pk == first.batch.pk
assert sorted(h.pk for h in again.holdings) == sorted(h.pk for h in first.holdings)
assert [o.pk for o in again.observations] == [o.pk for o in first.observations]
assets = Asset.objects.count()
for changed in ([(GRAM, "1.6"), (eur, "2")], [(GRAM, "1.5")],
                [(GRAM, "1.5"), (eur, "2"), ({"kind": "gold", "unit": "tam", "karat": 22}, "1")]):
    rejects(lambda: update(acc, changed, amount="4", day=YESTERDAY, key=key, version=1), code="key_conflict")
rejects(lambda: update(acc, [(GRAM, "1.5"), (eur, "2")], day=YESTERDAY, key=key, version=1), code="key_conflict")
assert Asset.objects.count() == assets and fresh(acc).version == 2
# a cash-only submission keeps the TASK-003 fingerprint shape, so stored keys still replay
import hashlib, json
key = uuid4()
batch = update(acc, amount="9", day=TODAY - timedelta(days=2), key=key).batch
old = {"kind": "balance_update", "items": [[acc.pk, 2, 900, (TODAY - timedelta(days=2)).isoformat(), ""]]}
assert batch.fingerprint == hashlib.sha256(json.dumps(old, separators=(",", ":")).encode()).hexdigest()
''')


def test_foreign_and_missing_ids_look_the_same(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc, theirs = account(), account(other, "B")
their_asset = get_or_create_asset(other, **GRAM)
before = counts()
def attempt(account_id, asset_id):
    return rejects(lambda: record_balance_update(owner, changes=[BalanceChange(
        account_id, 1, None, YESTERDAY, "", (HoldingChange(asset_id, "1"),))], submission_key=uuid4(), clock=clock))
mine = get_or_create_asset(owner, **GRAM)
errors = [attempt(acc.pk, their_asset.pk), attempt(acc.pk, 10**9), attempt(theirs.pk, mine.pk)]
assert len({(e.code, str(e)) for e in errors}) == 1 and errors[0].code == "not_found"
rejects(lambda: update(theirs, [({"kind": "currency", "currency": "TRY"}, "1")], day=YESTERDAY, version=1), code="not_found")
assert counts() == before[:3] + (before[3] + 1,)  # only my explicit gram asset; no orphan TRY
assert not recorded_accounts(owner, clock=clock)["accounts"][0]["holdings"]
''')


def test_account_kind_is_part_of_the_creation_intent(run_django, migrated_prototype):
    run_django(SETUP + r'''
key = uuid4()
args = dict(name="Invest", currency="USD", opening_balance="1", submission_key=key, clock=clock)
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
acc = account()
row = update(acc, [(GRAM, "1")]).holdings[0]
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


def test_update_form_saves_and_shows_holdings(run_django, migrated_prototype):
    run_django(WEB + r'''
response = client.post("/accounts/create/", {"name": "Invest", "kind": "investment", "currency": "USD",
    "opening_balance": "10", "submission_key": str(uuid4()), "csrfmiddlewaretoken":
    re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', client.get("/accounts/create/").content.decode())[1]})
assert response.status_code == 302
acc = Account.objects.get()
assert acc.kind == "investment"
response = client.get(path(acc))
assert "no-store" in response["Cache-Control"]
html = response.content.decode()
assert f'value="{TODAY.isoformat()}"' in html and f'max="{TODAY.isoformat()}"' in html
assert 'value="currency:USD"' not in html and 'value="currency:TRY"' in html
assert f'href="{path(acc)}"' in client.get("/accounts/").content.decode()
data = form_data(acc, effective_date=YESTERDAY.isoformat(), asset_1="gold:ceyrek", karat_1="22", quantity_1="2",
                 asset_3="gold:gram", quantity_3="1.25", asset_4="currency:EUR", quantity_4="3")
response = client.post(path(acc), data)
assert response.status_code == 302 and response.url == f"/accounts/?updated={acc.pk}"
assert client.post(path(acc), data).status_code == 302  # double submit replays
assert HoldingObservation.objects.count() == 3 and BalanceObservation.objects.count() == 1  # empty cash: unchanged
assert set(Asset.objects.values_list("unit", "karat")) == {("ceyrek", 22), ("gram", 0), ("", 0)}
page = client.get(response.url).content.decode()
for text in ("Güncelleme kaydedildi", "2 çeyrek altın (22 ayar)", "1.25 gr altın", "3 EUR", "Yatırım", "fiyatı bilinmeyen"):
    assert text in page, text
dashboard = client.get("/")
assert not dashboard.context["total_complete"] and "Değeri bilinmeyen: " in dashboard.content.decode()
data = form_data(acc, cash="12.50", reason="fix")
assert client.post(path(acc), data).status_code == 302
page = client.get("/accounts/").content.decode()
assert "12.50" in page and "Nakit bakiyesi" in page
''')


def test_update_form_errors_preserve_input_and_write_nothing(run_django, migrated_prototype):
    run_django(WEB + r'''
acc = account()
before = counts()
tomorrow = (TODAY + timedelta(days=1)).isoformat()
for overrides, field, text in (
    ({}, "__all__", "en az bir varlık"),
    ({"cash": "1,5"}, "cash", "virgül"),
    ({"asset_1": "gold:gram"}, "quantity_1", "Miktar girin"),
    ({"quantity_2": "4"}, "asset_2", "hangi varlığa"),
    ({"asset_1": "gold:gram", "quantity_1": "1.123456789"}, "quantity_1", "8 ondalık"),
    ({"asset_1": "gold:tam", "karat_1": "", "quantity_1": "1"}, "karat_1", "Ayar seçin"),
    ({"asset_1": "gold:tam", "karat_1": "21", "quantity_1": "1"}, "karat_1", "Geçerli bir seçenek seçin"),
    ({"asset_1": "currency:USD", "quantity_1": "1"}, "asset_1", "Geçerli bir seçenek seçin"),
    ({"asset_1": "gold:gram", "quantity_1": "1", "asset_2": "gold:gram", "quantity_2": "2"}, "asset_2", "yalnızca bir satırda"),
    ({"cash": "1"}, "__all__", "düzeltme nedeni"),
    ({"asset_1": "gold:gram", "quantity_1": "1", "effective_date": tomorrow}, "__all__", "gelecekte"),
    ({"cash": "1", "expected_version": "7", "reason": "x"}, "__all__", "değişti"),
):
    data = form_data(acc, **overrides)
    response = client.post(path(acc), data)
    assert response.status_code == 200, overrides
    assert "no-store" in response["Cache-Control"]
    assert ("yeniden aç" in response.content.decode()) == (text == "değişti"), overrides
    form = response.context["form"]
    errors = form.non_field_errors() if field == "__all__" else form.errors.get(field, [])
    assert errors and any(text in e for e in errors), (overrides, form.errors)
    for name, value in overrides.items():
        assert str(form[name].value()) == value
    assert str(form["submission_key"].value()) == data["submission_key"]
    assert "Girdiğiniz bilgiler korundu" in response.content.decode()
assert counts() == before and fresh(acc).version == 1
''')


def test_stale_or_reused_form_reopens_with_a_fresh_get(run_django, migrated_prototype):
    run_django(WEB + r'''
acc = account()
first = form_data(acc, cash="1", reason="a")
stale = form_data(acc, cash="2", reason="b")
assert client.post(path(acc), first).status_code == 302
link = f'href="{path(acc)}">Formu güncel bilgilerle yeniden aç'
for data, message in ((stale, "değişti"), (dict(first, cash="3"), "farklı bilgilerle")):
    response = client.post(path(acc), data)
    html = response.content.decode()
    assert response.status_code == 200 and message in html and link in html
    # the version and key are not bumped behind the user's back
    form = response.context["form"]
    assert str(form["expected_version"].value()) == data["expected_version"]
    assert str(form["submission_key"].value()) == data["submission_key"]
again = form_data(acc, cash="4", reason="c")
assert again["expected_version"] == "2" and again["submission_key"] != stale["submission_key"]
assert client.post(path(acc), again).status_code == 302
assert fresh(acc).version == 3
''')


def test_update_form_is_owner_scoped_and_csrf_protected(run_django, migrated_prototype):
    run_django(WEB + r'''
acc, theirs = account(), account(other, "Their private account")
data = form_data(acc, cash="1", reason="x")
assert client.get(path(theirs)).status_code == 404
assert client.post(path(theirs), data).status_code == 404
assert client.get("/accounts/999999/guncelle/").status_code == 404
assert client.post(path(acc), dict(data, csrfmiddlewaretoken="")).status_code == 403
assert client.put(path(acc), HTTP_X_CSRFTOKEN=data["csrfmiddlewaretoken"]).status_code == 405
assert Client(HTTP_HOST="127.0.0.1").get(path(acc)).url.startswith("/login/")
owner.is_staff = True
owner.save()
assert client.get(path(acc)).status_code == 403
assert BalanceObservation.objects.count() == 2
''')
