"""TASK-008A: dated manual prices, valuation, freshness and Fiyatlar UI (TC-005/011/012/072)."""

from test_accounts import SETUP as BASE_SETUP

PRICE_SETUP = BASE_SETUP + r'''
import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4
from django.core.exceptions import PermissionDenied
from django.db import OperationalError, connection
from django.test.utils import CaptureQueriesContext
from finance_tracker.finance_rules import STALE_PRICE_DAYS, is_price_stale
from finance_tracker.django_app.models import (
    Account, Asset, BalanceObservation, HoldingObservation, PriceObservation,
    UpdateBatch, UserSettings,
)
from finance_tracker.django_app.services import (
    CurrencyLockedError, UpdateError,
    account_detail_summary, create_savings_account, get_or_create_asset,
    net_contributions, price_list, record_money_flow, record_price,
    recorded_accounts, set_account_archived, set_reporting_currency,
)

other = User.objects.create_user("other@example.invalid", password)

def at(y, m, d, hour=12, minute=0):
    instant = datetime(y, m, d, hour, minute, tzinfo=timezone.utc)
    return lambda: instant

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 20)
clock = lambda: NOW

def make_account(who=owner, name="Hesap", unit="USD", amount="100.00", when=None):
    return create_savings_account(
        who, name=name, unit=unit, opening_balance=amount,
        submission_key=uuid4(), clock=when or clock,
    ).account

def asset_for(who, unit):
    if unit == "gold":
        return Asset.objects.get(owner=who, kind="gold", currency="", unit="gram", karat=0)
    return Asset.objects.get(owner=who, kind="currency", currency=unit, unit="", karat=0)

def rejects(fn, exc=UpdateError, code=None):
    try:
        fn()
    except exc as error:
        if code is not None:
            assert error.code == code, (error.code, str(error))
        return error
    raise AssertionError("expected rejection")

def signed_in(who=owner, *, csrf=False):
    c = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=csrf)
    c.force_login(who)
    return c

def dashboard_data(client):
    """The page, and the distribution by account next to the number of accounts with an unknown part."""
    res = client.get("/")
    assert res.status_code == 200
    html = res.content.decode()
    match = re.search(r'<script id="overview-data" type="application/json">(.*?)</script>', html, re.S)
    if match is None:
        return html, None
    return html, json.loads(match[1]) | {"slices": res.context["account_slices"]}
'''


def test_cash_plus_priced_holding_and_half_even_per_holding_rounding(run_django, migrated_prototype):
    run_django(PRICE_SETUP + r'''
# FR-012 / TC-012: 1000 cash + 10 units x 20 = 1200.
make_account(owner, "Nakit", "USD", "1000.00")
eur_acc = make_account(owner, "Euro", "EUR", "10.00")
eur = asset_for(owner, "EUR")
res = record_price(
    owner, asset_id=eur.pk, expected_latest_id=0, unit_price="20",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
)
assert res.created and res.price.unit_price == Decimal("20")
view = recorded_accounts(owner, clock=clock)
assert view["total_complete"] and view["total_balance"] == "1,200.00"
assert view["unpriced_holdings"] == [] and view["chart"]["unknown"] == 0
eur_card = next(c for c in view["accounts"] if c["id"] == eur_acc.pk)
assert eur_card["minor"] == 20000 and eur_card["value"] == "200.00"
assert eur_card["price_date"] == TODAY and not eur_card["stale"]
detail = account_detail_summary(owner, eur_acc.pk, clock=clock)
assert detail["minor"] == 20000 and detail["value"] == "200.00"
assert detail["price_date"] == TODAY and not detail["stale"]

# Half-even at .5 boundaries both ways and per-holding rounding before sum.
u2 = User.objects.create_user("round@example.invalid", password)
set_reporting_currency(u2, "USD")
e1 = make_account(u2, "EUR 1", "EUR", "1.00", when=at(2026, 12, 18))
e2 = make_account(u2, "EUR 2", "EUR", "1.00", when=at(2026, 12, 18))
eur2 = asset_for(u2, "EUR")
# 1 * 0.005 = 0.005 USD -> 0.5 cents -> rounds half-even DOWN to 0 cents each; sum = 0 (not 1).
p1 = record_price(u2, asset_id=eur2.pk, expected_latest_id=0, unit_price="0.005",
                  effective_date=date(2026, 12, 18), submission_key=uuid4(), clock=clock).price
v_even_down = recorded_accounts(u2, clock=at(2026, 12, 18))
assert v_even_down["total_balance"] == "0.00"
assert [c["minor"] for c in v_even_down["accounts"]] == [0, 0]

# 1 * 0.015 = 0.015 USD -> 1.5 cents -> rounds half-even UP to 2 cents each; sum = 4 cents (not 3).
p2 = record_price(u2, asset_id=eur2.pk, expected_latest_id=p1.pk, unit_price="0.015",
                  effective_date=date(2026, 12, 19), submission_key=uuid4(), clock=clock).price
v_even_up = recorded_accounts(u2, clock=at(2026, 12, 19))
assert v_even_up["total_balance"] == "0.04"
assert [c["minor"] for c in v_even_up["accounts"]] == [2, 2]

# 1 * 0.025 -> 2.5 cents -> rounds half-even DOWN to 2 cents each; sum = 4 cents (not 5).
p3 = record_price(u2, asset_id=eur2.pk, expected_latest_id=p2.pk, unit_price="0.025",
                  effective_date=date(2026, 12, 20), submission_key=uuid4(), clock=clock).price
v_even_down2 = recorded_accounts(u2, clock=clock)
assert v_even_down2["total_balance"] == "0.04"
assert [c["minor"] for c in v_even_down2["accounts"]] == [2, 2]

# 1 * 0.035 -> 3.5 cents -> rounds half-even UP to 4 cents each; sum = 8 cents (not 7).
record_price(u2, asset_id=eur2.pk, expected_latest_id=p3.pk, unit_price="0.035",
             effective_date=date(2026, 12, 20), submission_key=uuid4(), clock=clock)
v_even_up2 = recorded_accounts(u2, clock=clock)
assert v_even_up2["total_balance"] == "0.08"
assert [c["minor"] for c in v_even_up2["accounts"]] == [4, 4]
''')


def test_missing_price_incomplete_and_zero_quantity_known_zero(run_django, migrated_prototype):
    run_django(PRICE_SETUP + r'''
make_account(owner, "Nakit", "USD", "500.00")
gold_open = make_account(owner, "Altın", "gold", "2.5")
eur_zero = make_account(owner, "Boş Euro", "EUR", "0")
view = recorded_accounts(owner, clock=clock)
assert not view["total_complete"]
assert view["total_balance"] == "500.00"
assert view["chart"]["unknown"] == 1
assert view["unpriced_holdings"] == ["2.5 Gram altın"]
gold_card = next(c for c in view["accounts"] if c["id"] == gold_open.pk)
eur_card = next(c for c in view["accounts"] if c["id"] == eur_zero.pk)
assert gold_card["minor"] is None and gold_card["value"] is None
assert eur_card["minor"] == 0 and eur_card["value"] == "0.00" and not eur_card["stale"]
assert [s["name"] for s in view["account_slices"]] == ["Boş Euro", "Nakit"]

# Zero-only portfolio without any price is complete and known zero.
u0 = User.objects.create_user("zero@example.invalid", password)
g0 = make_account(u0, "Boş Altın", "gold", "0")
v0 = recorded_accounts(u0, clock=clock)
assert v0["total_complete"] and v0["total_balance"] == "0.00" and v0["chart"]["unknown"] == 0
d0 = account_detail_summary(u0, g0.pk, clock=clock)
assert d0["minor"] == 0 and d0["value"] == "0.00" and d0["price_date"] is None and not d0["stale"]
''')


def test_dates_istanbul_midnight_future_isolation_backdating_and_corrections(run_django, migrated_prototype):
    run_django(PRICE_SETUP + r'''
gold_acc = make_account(owner, "Altın", "gold", "2")
gold = asset_for(owner, "gold")

# Istanbul (UTC+3): 2026-12-20 20:59Z is 2026-12-20 23:59 TRT; 21:00Z is 2026-12-21 00:00 TRT.
before_midnight = at(2026, 12, 20, 20, 59)
at_midnight = at(2026, 12, 20, 21, 0)
rejects(lambda: record_price(
    owner, asset_id=gold.pk, expected_latest_id=0, unit_price="100",
    effective_date=date(2026, 12, 21), submission_key=uuid4(), clock=before_midnight,
), code="invalid")
p_dec20 = record_price(
    owner, asset_id=gold.pk, expected_latest_id=0, unit_price="100",
    effective_date=date(2026, 12, 20), submission_key=uuid4(), clock=before_midnight,
).price
# At 21:00Z (2026-12-21 TRT), Dec 21 is allowed and Dec 22 is refused.
rejects(lambda: record_price(
    owner, asset_id=gold.pk, expected_latest_id=p_dec20.pk, unit_price="120",
    effective_date=date(2026, 12, 22), submission_key=uuid4(), clock=at_midnight,
), code="invalid")
p_dec21 = record_price(
    owner, asset_id=gold.pk, expected_latest_id=p_dec20.pk, unit_price="120",
    effective_date=date(2026, 12, 21), submission_key=uuid4(), clock=at_midnight,
).price

# Historical valuation on Dec 20 NEVER uses the Dec 21 price.
v_hist = recorded_accounts(owner, clock=before_midnight)
assert v_hist["total_balance"] == "200.00" and v_hist["accounts"][0]["price_date"] == date(2026, 12, 20)
d_hist = account_detail_summary(owner, gold_acc.pk, clock=before_midnight)
assert d_hist["value"] == "200.00" and d_hist["price_date"] == date(2026, 12, 20)
p_hist = price_list(owner, clock=before_midnight)["prices"][0]
assert p_hist["price"] == "100" and p_hist["effective_date"] == date(2026, 12, 20)
# Valuation on Dec 21 uses Dec 21 price.
v_next = recorded_accounts(owner, clock=at_midnight)
assert v_next["total_balance"] == "240.00" and v_next["accounts"][0]["price_date"] == date(2026, 12, 21)

# Past-dated price entered later does NOT override the newer price.
p_dec15 = record_price(
    owner, asset_id=gold.pk, expected_latest_id=p_dec21.pk, unit_price="80",
    effective_date=date(2026, 12, 15), submission_key=uuid4(), clock=at_midnight,
).price
v_after_past = recorded_accounts(owner, clock=at_midnight)
assert v_after_past["total_balance"] == "240.00" and v_after_past["accounts"][0]["price_date"] == date(2026, 12, 21)
assert price_list(owner, clock=at_midnight)["prices"][0]["price"] == "120"

# Same-date correction supersedes tip with reason "Fiyat düzeltmesi" and keeps old row.
p_dec21_fix = record_price(
    owner, asset_id=gold.pk, expected_latest_id=p_dec15.pk, unit_price="130",
    effective_date=date(2026, 12, 21), submission_key=uuid4(), clock=at_midnight,
).price
assert p_dec21_fix.supersedes_id == p_dec21.pk
assert p_dec21_fix.reason == "Fiyat düzeltmesi"
assert PriceObservation.objects.filter(owner=owner, asset=gold).count() == 4
assert recorded_accounts(owner, clock=at_midnight)["total_balance"] == "260.00"
assert account_detail_summary(owner, gold_acc.pk, clock=at_midnight)["value"] == "260.00"

# Identical price on the same date as the tip with a new key is rejected and writes nothing.
before_count = PriceObservation.objects.count()
rejects(lambda: record_price(
    owner, asset_id=gold.pk, expected_latest_id=p_dec21_fix.pk, unit_price="130.00",
    effective_date=date(2026, 12, 21), submission_key=uuid4(), clock=at_midnight,
), code="invalid")
assert PriceObservation.objects.count() == before_count

# Same price on a NEW date IS allowed (explicit freshness confirmation, FR-050).
p_dec22 = record_price(
    owner, asset_id=gold.pk, expected_latest_id=p_dec21_fix.pk, unit_price="130",
    effective_date=date(2026, 12, 22), submission_key=uuid4(), clock=at(2026, 12, 22),
).price
assert p_dec22.supersedes_id is None and p_dec22.reason == ""

# Same-date correction with an older recorded_at still wins over the superseded row.
record_price(
    owner, asset_id=gold.pk, expected_latest_id=p_dec22.pk, unit_price="135",
    effective_date=date(2026, 12, 22), submission_key=uuid4(), clock=at(2026, 12, 22, 10, 0),
)
assert account_detail_summary(owner, gold_acc.pk, clock=at(2026, 12, 22))["value"] == "270.00"
''')


def test_stale_threshold_7_vs_8_days_and_viewing_writes_nothing(run_django, migrated_prototype):
    run_django(PRICE_SETUP + r'''
assert STALE_PRICE_DAYS == 7
assert not is_price_stale(date(2026, 12, 13), date(2026, 12, 20))
assert is_price_stale(date(2026, 12, 12), date(2026, 12, 20))

acc = make_account(owner, "Altın", "gold", "3", when=at(2026, 12, 10))
gold = asset_for(owner, "gold")
p = record_price(
    owner, asset_id=gold.pk, expected_latest_id=0, unit_price="100",
    effective_date=date(2026, 12, 10), submission_key=uuid4(), clock=at(2026, 12, 10),
).price

# Exactly 7 days later (Dec 17): NOT stale.
v7 = recorded_accounts(owner, clock=at(2026, 12, 17))
assert v7["total_balance"] == "300.00" and v7["total_complete"]
assert not v7["accounts"][0]["stale"] and v7["stale_prices"] == []
assert not account_detail_summary(owner, acc.pk, clock=at(2026, 12, 17))["stale"]
assert not price_list(owner, clock=at(2026, 12, 17))["prices"][0]["stale"]

# 8 days later (Dec 18): stale, STILL counted, marked stale everywhere.
v8 = recorded_accounts(owner, clock=at(2026, 12, 18))
assert v8["total_balance"] == "300.00" and v8["total_complete"]
assert v8["accounts"][0]["stale"] and v8["accounts"][0]["price_date"] == date(2026, 12, 10)
assert len(v8["stale_prices"]) == 1 and v8["stale_prices"][0]["effective_date"] == date(2026, 12, 10)
assert account_detail_summary(owner, acc.pk, clock=at(2026, 12, 18))["stale"]
assert price_list(owner, clock=at(2026, 12, 18))["prices"][0]["stale"]

# Viewing services and pages NEVER writes a price or changes its date.
before_prices = list(PriceObservation.objects.values_list("pk", "effective_date", "recorded_at"))
before_batches = UpdateBatch.objects.count()
c = signed_in(owner)
for url in ("/", "/accounts/", f"/accounts/{acc.pk}/", "/fiyatlar/"):
    assert c.get(url).status_code == 200
assert list(PriceObservation.objects.values_list("pk", "effective_date", "recorded_at")) == before_prices
assert UpdateBatch.objects.count() == before_batches
p.refresh_from_db()
assert p.effective_date == date(2026, 12, 10)
''')


def test_invalid_inputs_replay_conflict_stale_and_busy(run_django, migrated_prototype):
    run_django(PRICE_SETUP + r'''
make_account(owner, "Euro", "EUR", "5")
eur = asset_for(owner, "EUR")
before = PriceObservation.objects.count()
for bad_price in (
    "0", "0.00", "-1", "-0.01", "NaN", "Infinity", "-Infinity",
    "1e5", "1E2", "1.123456789", "1.000000000", "", "  ", "1,5",
    "1000000000000000000000000000000", 1.5, True, False, None, Decimal("NaN"), Decimal("Infinity"),
):
    rejects(lambda bp=bad_price: record_price(
        owner, asset_id=eur.pk, expected_latest_id=0, unit_price=bp,
        effective_date=TODAY, submission_key=uuid4(), clock=clock,
    ), code="invalid")
for bad_date in ("2026-12-20", NOW, None, 20261220):
    rejects(lambda bd=bad_date: record_price(
        owner, asset_id=eur.pk, expected_latest_id=0, unit_price="1.1",
        effective_date=bd, submission_key=uuid4(), clock=clock,
    ), code="invalid")
rejects(lambda: record_price(
    owner, asset_id=eur.pk, expected_latest_id=-1, unit_price="1.1",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
), code="invalid")
rejects(lambda: record_price(
    owner, asset_id=eur.pk, expected_latest_id=True, unit_price="1.1",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
), code="invalid")
assert PriceObservation.objects.count() == before

# Replay, key_conflict, stale id.
k = uuid4()
first = record_price(
    owner, asset_id=eur.pk, expected_latest_id=0, unit_price="1.10",
    effective_date=TODAY, submission_key=k, clock=clock,
)
assert first.created
replay = record_price(
    owner, asset_id=eur.pk, expected_latest_id=0, unit_price="1.1",
    effective_date=TODAY, submission_key=k, clock=clock,
)
assert not replay.created and replay.batch.pk == first.batch.pk and replay.price.pk == first.price.pk
assert PriceObservation.objects.count() == 1

rejects(lambda: record_price(
    owner, asset_id=eur.pk, expected_latest_id=0, unit_price="1.2",
    effective_date=TODAY, submission_key=k, clock=clock,
), code="key_conflict")
rejects(lambda: record_price(
    owner, asset_id=eur.pk, expected_latest_id=0, unit_price="1.10",
    effective_date=TODAY - timedelta(days=1), submission_key=k, clock=clock,
), code="key_conflict")
make_account(owner, "Altın", "gold", "1")
gold = asset_for(owner, "gold")
rejects(lambda: record_price(
    owner, asset_id=gold.pk, expected_latest_id=0, unit_price="1.10",
    effective_date=TODAY, submission_key=k, clock=clock,
), code="key_conflict")
rejects(lambda: record_price(
    owner, asset_id=eur.pk, expected_latest_id=0, unit_price="1.2",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
), code="stale")
assert PriceObservation.objects.count() == 1

# Database lock -> busy.
with patch("finance_tracker.django_app.services.Asset.objects.select_for_update",
           side_effect=OperationalError("database is locked")):
    rejects(lambda: record_price(
        owner, asset_id=eur.pk, expected_latest_id=first.price.pk, unit_price="1.2",
        effective_date=TODAY, submission_key=uuid4(), clock=clock,
    ), code="busy")
''')


def test_overflow_archived_isolation_reporting_refusal_currency_lock_and_net_contributions(run_django, migrated_prototype):
    run_django(PRICE_SETUP + r'''
# Huge quantity x price -> unknown and HTTP 200 (never 0, never 500).
make_account(owner, "Nakit", "USD", "10.00")
huge = make_account(owner, "Dev Altın", "gold", "99999999999999999999")
gold = asset_for(owner, "gold")
record_price(
    owner, asset_id=gold.pk, expected_latest_id=0, unit_price="99999999999999999999",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
)
v_ov = recorded_accounts(owner, clock=clock)
assert not v_ov["total_complete"] and v_ov["total_balance"] == "10.00" and v_ov["chart"]["unknown"] == 1
huge_card = next(c for c in v_ov["accounts"] if c["id"] == huge.pk)
assert huge_card["minor"] is None and huge_card["value"] is None and huge_card["price_overflow"]
huge_detail = account_detail_summary(owner, huge.pk, clock=clock)
assert huge_detail["minor"] is None and huge_detail["value"] is None and huge_detail["price_overflow"]
c = signed_in(owner)
for url in ("/", "/accounts/", f"/accounts/{huge.pk}/"):
    res = c.get(url)
    assert res.status_code == 200, url
assert "değer bilinmiyor" in c.get("/").content.decode()

# Total overflow -> HTTP 200, total unknown with message, individual account values stay.
ov_user = User.objects.create_user("ov@example.invalid", password)
make_account(ov_user, "Büyük 1", "USD", "92233720368547758.07")
make_account(ov_user, "Büyük 2", "USD", "92233720368547758.07")
v_tot = recorded_accounts(ov_user, clock=clock)
assert v_tot["total_overflow"] and v_tot["total_balance"] is None and not v_tot["total_complete"]
assert [a["minor"] for a in v_tot["accounts"]] == [2**63 - 1, 2**63 - 1]
c_ov = signed_in(ov_user)
ov_html, ov_data = dashboard_data(c_ov)
assert "Bilinmiyor" in re.search(r'<div class="total[^"]*">(.*?)</div>', ov_html, re.S)[1]
assert "desteklenen sınırı aşıyor" in ov_html
assert "92,233,720,368,547,758.07" in ov_html
assert [s["minor"] for s in ov_data["slices"]] == [2**63 - 1, 2**63 - 1]
assert c_ov.get("/accounts/").status_code == 200
assert "desteklenen sınırı aşıyor" in c_ov.get("/accounts/").content.decode()

# Archived account excluded from total, chart, unpriced and stale lists.
arch_user = User.objects.create_user("arch@example.invalid", password)
make_account(arch_user, "Aktif", "USD", "50.00", when=at(2026, 12, 10))
arch_eur = make_account(arch_user, "Arşiv Euro", "EUR", "100.00", when=at(2026, 12, 10))
eur_a = asset_for(arch_user, "EUR")
record_price(arch_user, asset_id=eur_a.pk, expected_latest_id=0, unit_price="2",
             effective_date=date(2026, 12, 10), submission_key=uuid4(), clock=at(2026, 12, 10))
set_account_archived(arch_user, account_id=arch_eur.pk, expected_version=1, archived=True, clock=at(2026, 12, 10))
v_arch = recorded_accounts(arch_user, clock=at(2026, 12, 20))
assert v_arch["total_complete"] and v_arch["total_balance"] == "50.00" and v_arch["stale_prices"] == []
assert [s["name"] for s in v_arch["account_slices"]] == ["Aktif"]

# Second owner's price is NEVER used; foreign asset 404; staff 403; anonymous redirect.
make_account(other, "Diğer Altın", "gold", "1")
other_gold = asset_for(other, "gold")
assert recorded_accounts(other, clock=clock)["accounts"][0]["minor"] is None
rejects(lambda: record_price(
    other, asset_id=gold.pk, expected_latest_id=0, unit_price="10",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
), code="not_found")
c_other = signed_in(other)
assert c_other.post(f"/fiyatlar/{gold.pk}/", {
    "unit_price": "10", "effective_date": TODAY.isoformat(),
    "expected_latest_id": "0", "submission_key": str(uuid4()),
}).status_code == 404
anon = Client(HTTP_HOST="127.0.0.1")
assert anon.get("/fiyatlar/").status_code == 302 and anon.get("/fiyatlar/").url.startswith("/login/")
staff = User.objects.create_user("staff@example.invalid", password, is_staff=True)
c_staff = signed_in(staff)
assert c_staff.get("/fiyatlar/").status_code == 403
assert c_staff.post(f"/fiyatlar/{other_gold.pk}/", {}).status_code == 403
rejects(lambda: price_list(staff, clock=clock), exc=PermissionDenied)

# Unheld asset (no holding observation) is refused with not_found and HTTP 404.
unheld_try = get_or_create_asset(other, kind="currency", currency="TRY")
assert unheld_try.pk not in [p["asset_id"] for p in price_list(other, clock=clock)["prices"]]
rejects(lambda: record_price(
    other, asset_id=unheld_try.pk, expected_latest_id=0, unit_price="0.03",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
), code="not_found")
assert c_other.post(f"/fiyatlar/{unheld_try.pk}/", {
    "unit_price": "0.03", "effective_date": TODAY.isoformat(),
    "expected_latest_id": "0", "submission_key": str(uuid4()),
}).status_code == 404
assert c_other.post(f"/fiyatlar/{unheld_try.pk}/", {
    "unit_price": "bad", "effective_date": TODAY.isoformat(),
    "expected_latest_id": "0", "submission_key": str(uuid4()),
}).status_code == 404

# Reporting-currency asset is excluded and refused with not_found and 404 even if a holding row exists.
rep_asset = Asset.objects.create(owner=other, kind="currency", currency="USD", unit="", karat=0)
rep_batch = UpdateBatch.objects.create(owner=other, submission_key=uuid4(), fingerprint="r" * 64, recorded_at=NOW)
other_gold_acc = Account.objects.get(owner=other, name="Diğer Altın")
HoldingObservation.objects.create(
    owner=other, account=other_gold_acc, asset=rep_asset, batch=rep_batch,
    quantity=Decimal("1"), effective_date=TODAY, recorded_at=NOW, origin="owner",
)
assert rep_asset.pk not in [p["asset_id"] for p in price_list(other, clock=clock)["prices"]]
rejects(lambda: record_price(
    other, asset_id=rep_asset.pk, expected_latest_id=0, unit_price="1",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
), code="not_found")
assert c_other.post(f"/fiyatlar/{rep_asset.pk}/", {
    "unit_price": "1", "effective_date": TODAY.isoformat(),
    "expected_latest_id": "0", "submission_key": str(uuid4()),
}).status_code == 404
assert c_other.post(f"/fiyatlar/{rep_asset.pk}/", {
    "unit_price": "bad", "effective_date": TODAY.isoformat(),
    "expected_latest_id": "0", "submission_key": str(uuid4()),
}).status_code == 404

# Reporting currency stays locked once a held asset has a price (account already locks currency).
lock_user = User.objects.create_user("lockprice@example.invalid", password)
set_reporting_currency(lock_user, "USD")
make_account(lock_user, "Altın Kilit", "gold", "1")
a_gold = asset_for(lock_user, "gold")
record_price(
    lock_user, asset_id=a_gold.pk, expected_latest_id=0, unit_price="85",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
)
lock_err = rejects(lambda: set_reporting_currency(lock_user, "EUR"), exc=CurrencyLockedError)
assert str(lock_err) == "Hesap oluşturulduktan sonra para birimi değiştirilemez."

# DEC-052: a movement in another unit counts with the price of its date: 5 EUR x 1.5 = 7.50.
# Without a price it is unknown.
mov_user = User.objects.create_user("mov@example.invalid", password)
m_eur = make_account(mov_user, "Euro Akış", "EUR", "10.00")
m_eur_asset = asset_for(mov_user, "EUR")
record_money_flow(mov_user, account_id=m_eur.pk, expected_version=1, direction="add",
                  amount="5.00", submission_key=uuid4(), clock=clock)
assert net_contributions(mov_user, start=date(2026, 12, 19), end=TODAY, clock=clock) is None
record_price(mov_user, asset_id=m_eur_asset.pk, expected_latest_id=0, unit_price="1.5",
             effective_date=TODAY, submission_key=uuid4(), clock=clock)
assert net_contributions(mov_user, start=date(2026, 12, 19), end=TODAY, clock=clock) == 750
''')


def test_legacy_mixed_holdings_preserve_known_value_and_mark_incomplete(run_django, migrated_prototype):
    run_django(PRICE_SETUP + r'''
# 1. Reporting-currency account that also holds another asset (pre-DEC-048 rows):
# cash stays in known total and chart slice; extra holding makes total incomplete (unknown + 1).
u_cash = User.objects.create_user("mixcash@example.invalid", password)
set_reporting_currency(u_cash, "USD")
cash_acc = make_account(u_cash, "Karma Nakit", "USD", "1000.00")
gold_c = Asset.objects.create(owner=u_cash, kind="gold", currency="", unit="gram", karat=0)
b_c = UpdateBatch.objects.create(owner=u_cash, submission_key=uuid4(), fingerprint="c" * 64, recorded_at=NOW)
HoldingObservation.objects.create(
    owner=u_cash, account=cash_acc, asset=gold_c, batch=b_c,
    quantity=Decimal("2"), effective_date=TODAY, recorded_at=NOW, origin="owner",
)
vc = recorded_accounts(u_cash, clock=clock)
assert vc["total_balance"] == "1,000.00"
assert not vc["total_complete"]
assert vc["cash_complete"]
assert vc["chart"]["unknown"] == 1
assert vc["unpriced_holdings"] == ["2 Gram altın"]
assert vc["account_slices"] == [{"name": "Karma Nakit", "unit": "USD", "id": cash_acc.pk, "minor": 100000, "text": "USD 1,000.00", "share": "%100.0"}]
card_c = vc["accounts"][0]
assert card_c["minor"] == 100000 and card_c["balance"] == "1,000.00" and card_c["swatch"] == "USD"

# 2. Non-reporting account holding a second asset besides its own unit:
# priced unit value stays in total and chart slice; second asset is listed in unpriced_holdings and marks incomplete.
u_nonrep = User.objects.create_user("mixnonrep@example.invalid", password)
set_reporting_currency(u_nonrep, "USD")
eur_acc = make_account(u_nonrep, "Karma Euro", "EUR", "10.00")
eur_a = asset_for(u_nonrep, "EUR")
record_price(
    u_nonrep, asset_id=eur_a.pk, expected_latest_id=0, unit_price="20",
    effective_date=TODAY, submission_key=uuid4(), clock=clock,
)
gold_n = Asset.objects.create(owner=u_nonrep, kind="gold", currency="", unit="gram", karat=0)
b_n = UpdateBatch.objects.create(owner=u_nonrep, submission_key=uuid4(), fingerprint="n" * 64, recorded_at=NOW)
HoldingObservation.objects.create(
    owner=u_nonrep, account=eur_acc, asset=gold_n, batch=b_n,
    quantity=Decimal("3"), effective_date=TODAY, recorded_at=NOW, origin="owner",
)
vn = recorded_accounts(u_nonrep, clock=clock)
assert vn["total_balance"] == "200.00"
assert not vn["total_complete"]
assert vn["chart"]["unknown"] == 1
assert vn["unpriced_holdings"] == ["3 Gram altın"]
assert vn["account_slices"] == [{"name": "Karma Euro", "unit": "EUR", "id": eur_acc.pk, "minor": 20000, "text": "USD 200.00", "share": "%100.0"}]
card_n = vn["accounts"][0]
assert card_n["minor"] == 20000 and card_n["value"] == "200.00" and card_n["swatch"] == "EUR"

# 3. Non-reporting account with unpriced primary unit AND a second asset counts once in chart["unknown"].
try_acc = make_account(u_nonrep, "Fiyatsız TRY", "TRY", "50.00")
b_t = UpdateBatch.objects.create(owner=u_nonrep, submission_key=uuid4(), fingerprint="t" * 64, recorded_at=NOW)
HoldingObservation.objects.create(
    owner=u_nonrep, account=try_acc, asset=gold_n, batch=b_t,
    quantity=Decimal("1"), effective_date=TODAY, recorded_at=NOW, origin="owner",
)
vn2 = recorded_accounts(u_nonrep, clock=clock)
assert vn2["total_balance"] == "200.00"
assert not vn2["total_complete"]
assert vn2["chart"]["unknown"] == 2  # one for Karma Euro, one for Fiyatsız TRY (not 3)
assert vn2["unpriced_holdings"] == ["50 TRY", "4 Gram altın"]
''')


def test_query_count_stays_constant_with_accounts_and_assets(run_django, migrated_prototype):
    run_django(PRICE_SETUP + r'''
u = User.objects.create_user("qc@example.invalid", password)
make_account(u, "USD 1", "USD", "10")
make_account(u, "EUR 1", "EUR", "10")
eur = asset_for(u, "EUR")
record_price(u, asset_id=eur.pk, expected_latest_id=0, unit_price="1.1",
             effective_date=TODAY, submission_key=uuid4(), clock=clock)

with CaptureQueriesContext(connection) as q1_rec:
    recorded_accounts(u, clock=clock)
with CaptureQueriesContext(connection) as q1_pl:
    price_list(u, clock=clock)

# Add many more accounts and assets with prices.
for i in range(8):
    make_account(u, f"USD Extra {i}", "USD", "5")
    make_account(u, f"EUR Extra {i}", "EUR", "5")
make_account(u, "TRY 1", "TRY", "100")
make_account(u, "Altın 1", "gold", "2")
try_a = asset_for(u, "TRY")
gold_a = asset_for(u, "gold")
record_price(u, asset_id=try_a.pk, expected_latest_id=0, unit_price="0.03",
             effective_date=TODAY, submission_key=uuid4(), clock=clock)
record_price(u, asset_id=gold_a.pk, expected_latest_id=0, unit_price="85",
             effective_date=TODAY, submission_key=uuid4(), clock=clock)

with CaptureQueriesContext(connection) as q2_rec:
    recorded_accounts(u, clock=clock)
with CaptureQueriesContext(connection) as q2_pl:
    price_list(u, clock=clock)

assert len(q2_rec) == len(q1_rec), (len(q1_rec), len(q2_rec))
assert len(q2_pl) == len(q1_pl), (len(q1_pl), len(q2_pl))
''')


def test_prices_web_flow_ui_accessibility_csrf_and_chart_json_types(run_django, migrated_prototype):
    run_django(PRICE_SETUP + r'''
# Empty state when owner only has reporting-currency account.
usd_acc = make_account(owner, "Dolar Nakit", "USD", "1000.00")
c = signed_in(owner, csrf=True)
res_empty = c.get("/fiyatlar/")
assert res_empty.status_code == 200 and "no-store" in res_empty["Cache-Control"]
empty_html = res_empty.content.decode()
assert "Fiyat girilecek varlık yok" in empty_html
# Fiyatlar is the current item of the main nav.
nav_html = "".join(re.findall(r"<nav.*?</nav>", empty_html, re.S))
assert re.findall(r'href="([^"]*)" aria-current="page"', nav_html) == ["/fiyatlar/"]
# Reporting-currency account detail does NOT link to Fiyatlar.
usd_detail_html = c.get(f"/accounts/{usd_acc.pk}/").content.decode().split("<main", 1)[1]
assert 'href="/fiyatlar/"' not in usd_detail_html

# Create EUR and gold accounts -> cards appear on /fiyatlar/.
eur_acc = make_account(owner, "Euro Hesabı", "EUR", "10.00")
gold_acc = make_account(owner, "Altın Hesabı", "gold", "2")
eur = asset_for(owner, "EUR")
gold = asset_for(owner, "gold")

# Dashboard and Accounts link to /fiyatlar/ and do not contain "henüz değerlenmez".
dash_html, dash_data = dashboard_data(c)
assert 'href="/fiyatlar/"' in dash_html
assert "henüz değerlenmez" not in dash_html
assert "Bu tutar yeni birikim veya yatırım getirisi değildir. Borçlar dahil değildir." in dash_html
unpriced_acc_html = c.get("/accounts/").content.decode()
assert 'href="/fiyatlar/"' in unpriced_acc_html
assert "Fiyat girilmedi" in unpriced_acc_html
assert "Değeri henüz bilinmiyor." not in unpriced_acc_html
assert 'href="/fiyatlar/"' in c.get(f"/accounts/{eur_acc.pk}/").content.decode()
assert 'href="/fiyatlar/"' in c.get(f"/accounts/{gold_acc.pk}/").content.decode()

# GET /fiyatlar/ shows questions, "Fiyat girilmedi", inputmode=decimal, date max today.
get_res = c.get("/fiyatlar/")
html = get_res.content.decode()
assert "1 EUR kaç USD?" in html and "1 gram altın kaç USD?" in html
assert f'<section id="fiyat-{eur.pk}"' in html and f'<section id="fiyat-{gold.pk}"' in html
assert "Fiyat girilmedi" in html
assert 'inputmode="decimal"' in html
assert 'type="date"' in html

def form_tokens(page_html, asset_pk):
    block = re.search(rf'<form[^>]*action="/fiyatlar/{asset_pk}/#fiyat-{asset_pk}"[^>]*>(.*?)</form>', page_html, re.S)[1]
    return {
        name: re.search(rf'name="{name}"[^>]*value="([^"]*)"', block)[1]
        for name in ("csrfmiddlewaretoken", "expected_latest_id", "submission_key")
    }

# CSRF enforced on POST.
assert c.post(f"/fiyatlar/{eur.pk}/", {"unit_price": "20", "effective_date": TODAY.isoformat()}).status_code == 403

# Error re-render preserves ONLY that card's input and links error via aria-describedby.
eur_tokens = form_tokens(html, eur.pk)
gold_tokens = form_tokens(html, gold.pk)
bad_res = c.post(f"/fiyatlar/{eur.pk}/", {
    **eur_tokens, "unit_price": "1,5", "effective_date": "2026-12-19",
})
assert bad_res.status_code == 200 and "no-store" in bad_res["Cache-Control"]
bad_html = bad_res.content.decode()
eur_block = re.search(rf'<form[^>]*action="/fiyatlar/{eur.pk}/#fiyat-{eur.pk}"[^>]*>(.*?)</form>', bad_html, re.S)[1]
gold_block = re.search(rf'<form[^>]*action="/fiyatlar/{gold.pk}/#fiyat-{gold.pk}"[^>]*>(.*?)</form>', bad_html, re.S)[1]
assert 'value="1,5"' in eur_block and 'value="2026-12-19"' in eur_block
assert 'aria-describedby=' in eur_block and f'id="id_asset_{eur.pk}_unit_price_error"' in eur_block
assert 'value="1,5"' not in gold_block and 'errorlist' not in gold_block

# Future effective_date gives the effective_date field error with input kept.
with patch("finance_tracker.django_app.views.utc_now", side_effect=clock), \
     patch("finance_tracker.django_app.services.utc_now", side_effect=clock):
    fut_res = c.post(f"/fiyatlar/{eur.pk}/", {
        **eur_tokens, "unit_price": "21.5", "effective_date": "2026-12-21",
    })
assert fut_res.status_code == 200 and "no-store" in fut_res["Cache-Control"]
fut_html = fut_res.content.decode()
fut_eur_block = re.search(rf'<form[^>]*action="/fiyatlar/{eur.pk}/#fiyat-{eur.pk}"[^>]*>(.*?)</form>', fut_html, re.S)[1]
fut_gold_block = re.search(rf'<form[^>]*action="/fiyatlar/{gold.pk}/#fiyat-{gold.pk}"[^>]*>(.*?)</form>', fut_html, re.S)[1]
assert 'value="21.5"' in fut_eur_block and 'value="2026-12-21"' in fut_eur_block
fut_err = re.search(rf'<div id="id_asset_{eur.pk}_effective_date_error"[^>]*>(.*?)</div>', fut_eur_block, re.S)
assert fut_err and "Fiyat tarihi gelecekte olamaz." in fut_err[1]
assert 'value="2026-12-21"' not in fut_gold_block and 'errorlist' not in fut_gold_block
assert PriceObservation.objects.filter(owner=owner, asset=eur).count() == 0

# Valid POST saves price, redirects back with success message on THAT card only.
with patch("finance_tracker.django_app.views.utc_now", side_effect=clock), \
     patch("finance_tracker.django_app.services.utc_now", side_effect=clock):
    ok_res = c.post(f"/fiyatlar/{eur.pk}/", {
        **eur_tokens, "unit_price": "20", "effective_date": TODAY.isoformat(),
    }, follow=True)
assert ok_res.redirect_chain == [(f"/fiyatlar/?saved={eur.pk}#fiyat-{eur.pk}", 302)]
ok_html = ok_res.content.decode()
assert ok_html.count("Fiyat kaydedildi.") == 1
assert "USD 20" in ok_html and TODAY.isoformat() in ok_html

# Stale POST offers a reopen link.
with patch("finance_tracker.django_app.views.utc_now", side_effect=clock), \
     patch("finance_tracker.django_app.services.utc_now", side_effect=clock):
    stale_res = c.post(f"/fiyatlar/{eur.pk}/", {
        "csrfmiddlewaretoken": eur_tokens["csrfmiddlewaretoken"],
        "expected_latest_id": "0",
        "submission_key": str(uuid4()),
        "unit_price": "25",
        "effective_date": TODAY.isoformat(),
    })
stale_html = stale_res.content.decode()
assert stale_res.status_code == 200 and "değişti" in stale_html
assert 'href="/fiyatlar/">Sayfayı güncel bilgilerle yeniden aç</a>' in stale_html

# Non-stale service error (same price on same date) renders as non-field error on that card, no reopen link.
with patch("finance_tracker.django_app.views.utc_now", side_effect=clock), \
     patch("finance_tracker.django_app.services.utc_now", side_effect=clock):
    fresh_eur_tokens = form_tokens(c.get("/fiyatlar/").content.decode(), eur.pk)
    same_res = c.post(f"/fiyatlar/{eur.pk}/", {
        **fresh_eur_tokens,
        "unit_price": "20",
        "effective_date": TODAY.isoformat(),
    })
same_html = same_res.content.decode()
assert same_res.status_code == 200
same_eur_block = re.search(rf'<form[^>]*action="/fiyatlar/{eur.pk}/#fiyat-{eur.pk}"[^>]*>(.*?)</form>', same_html, re.S)[1]
same_gold_block = re.search(rf'<form[^>]*action="/fiyatlar/{gold.pk}/#fiyat-{gold.pk}"[^>]*>(.*?)</form>', same_html, re.S)[1]
same_err_box = re.search(r'<div class="form-errors"[^>]*>(.*?)</div>', same_eur_block, re.S)[1]
assert "Bu tarih için aynı fiyat zaten kayıtlı." in same_err_box
assert f'id="id_asset_{eur.pk}_unit_price_error"' not in same_eur_block
assert "Sayfayı güncel bilgilerle yeniden aç" not in same_html
assert "Bu tarih için aynı fiyat zaten kayıtlı." not in same_gold_block

# Save a stale price (8 days old) for gold -> check Ana ekran, Hesaplar, account page, and chart JSON types.
with patch("finance_tracker.django_app.views.utc_now", side_effect=clock), \
     patch("finance_tracker.django_app.services.utc_now", side_effect=clock):
    gold_tokens2 = form_tokens(c.get("/fiyatlar/").content.decode(), gold.pk)
    gold_post = c.post(f"/fiyatlar/{gold.pk}/", {
        **gold_tokens2, "unit_price": "80.5", "effective_date": "2026-12-12",
    })
    assert gold_post.status_code == 302 and gold_post["Location"] == f"/fiyatlar/?saved={gold.pk}#fiyat-{gold.pk}"
    dash_html, dash_data = dashboard_data(c)
    acc_html = c.get("/accounts/").content.decode()
    eur_page = c.get(f"/accounts/{eur_acc.pk}/").content.decode()
    gold_page = c.get(f"/accounts/{gold_acc.pk}/").content.decode()

# Total = 1000 + 10*20 + 2*80.5 = 1361.00.
assert "1,361.00" in dash_html
assert "Eski fiyat" in dash_html and "1 gram altın" in dash_html and "2026-12-12" in dash_html
assert "10 EUR" in dash_html and "≈ USD 200.00 · fiyat 2026-12-20" in dash_html
assert "2 Gram altın" in dash_html and "≈ USD 161.00 · fiyat 2026-12-12" in dash_html
# Hesaplar cards and account pages show quantity first, then ≈ value and explicit price date.
for page in (acc_html, eur_page):
    assert page.index("10 EUR") < page.index("≈ USD 200.00 · fiyat 2026-12-20")
for page in (acc_html, gold_page):
    assert page.index("2 Gram altın") < page.index("≈ USD 161.00 · fiyat 2026-12-12")
    assert "Eski fiyat" in page

# Chart JSON contains strictly int/str/list/dict, NEVER floats.
def assert_no_floats(node):
    assert type(node) is not float, node
    if isinstance(node, dict):
        for v in node.values():
            assert_no_floats(v)
    elif isinstance(node, list):
        for v in node:
            assert_no_floats(v)
assert_no_floats(dash_data)
assert dash_data["unknown"] == 0
assert sorted((s["name"], s["minor"]) for s in dash_data["slices"]) == [
    ("Altın Hesabı", 16100), ("Dolar Nakit", 100000), ("Euro Hesabı", 20000),
]
''')


HISTORY = r'''
def history(html, asset):
    """(cells of every row, note) of one card's closed price history; None without one."""
    card = re.search(rf'<section id="fiyat-{asset.pk}".*?</section>', html, re.S)[0]
    block = re.search(r'<details class="overview-table">\s*<summary>Fiyat geçmişi</summary>(.*?)</details>', card, re.S)
    if block is None:
        return None
    rows = re.findall(r"<tr>(.*?)</tr>", re.search(r"<tbody>(.*?)</tbody>", block[1], re.S)[1], re.S)
    clean = lambda text: " ".join(re.sub(r"<[^>]*>", " ", text).split())
    return [[clean(cell) for cell in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)] for row in rows], "en yeni 50" in block[1]
def save(who, asset, amount, day, when=clock):
    latest = PriceObservation.objects.filter(owner=who, asset=asset).order_by("-pk").values_list("pk", flat=True).first() or 0
    return record_price(who, asset_id=asset.pk, expected_latest_id=latest, unit_price=amount,
                        effective_date=day, submission_key=uuid4(), clock=when).price
'''


def test_price_history_keeps_corrected_prices_with_reason_and_local_time(run_django, migrated_prototype):
    run_django(PRICE_SETUP + HISTORY + r'''
make_account(owner, "Altın", "gold", "1"); make_account(owner, "Euro", "EUR", "1"); make_account(owner, "TL", "TRY", "1")
gold, eur, try_ = (asset_for(owner, unit) for unit in ("gold", "EUR", "TRY"))
save(owner, gold, "80.12345678", date(2026, 12, 19), at(2026, 12, 19, 21, 30))  # 00:30 on the 20th in Istanbul
save(owner, gold, "85", TODAY, at(2026, 12, 20, 9, 0))
save(owner, gold, "86.50", TODAY, at(2026, 12, 20, 10, 0))
save(owner, gold, "79", date(2026, 12, 1), at(2026, 12, 20, 11, 0))  # entered last, but describes an older day
save(owner, eur, "1.1", TODAY)
make_account(other, "Diğer Altın", "gold", "1")
save(other, asset_for(other, "gold"), "777.77", TODAY)

page = signed_in(owner).get("/fiyatlar/").content.decode()
assert history(page, gold) == ([
    ["2026-12-20 Kayıt: 2026-12-20 13:00", "USD 86.5 Elle", "Etkin Fiyat düzeltmesi"],
    ["2026-12-20 Kayıt: 2026-12-20 12:00", "USD 85 Elle", "Düzeltildi Fiyat düzeltmesi"],
    ["2026-12-19 Kayıt: 2026-12-20 00:30", "USD 80.12345678 Elle", "Etkin"],
    ["2026-12-01 Kayıt: 2026-12-20 14:00", "USD 79 Elle", "Etkin"],
], False)
assert history(page, eur) == ([["2026-12-20 Kayıt: 2026-12-20 15:00", "USD 1.1 Elle", "Etkin"]], False)
assert history(page, try_) is None  # no price yet: the card already says so
assert "777.77" not in page and "<details open" not in page
other_page = signed_in(other).get("/fiyatlar/").content.decode()
assert [row[1] for row in history(other_page, asset_for(other, "gold"))[0]] == ["USD 777.77 Elle"] and "86.5" not in other_page

# A stored reason is shown as text, never as markup.
PriceObservation.objects.filter(owner=owner, asset=eur).update(reason="<b>x</b>")
assert "<b>x</b>" not in signed_in(owner).get("/fiyatlar/").content.decode()
''')


def test_price_history_shows_the_newest_fifty_per_asset_in_one_query(run_django, migrated_prototype):
    run_django(PRICE_SETUP + HISTORY + r'''
make_account(owner, "Altın", "gold", "1"); make_account(owner, "Euro", "EUR", "1")
gold, eur = asset_for(owner, "gold"), asset_for(owner, "EUR")
first = date(2026, 10, 1)
with CaptureQueriesContext(connection) as before:
    price_list(owner, clock=clock)
for number in range(50):
    save(owner, gold, str(100 + number), first + timedelta(days=number))
save(owner, eur, "1.1", TODAY)
rows, note = history(signed_in(owner).get("/fiyatlar/").content.decode(), gold)
assert len(rows) == 50 and not note
save(owner, gold, "150", first + timedelta(days=50))
page = signed_in(owner).get("/fiyatlar/").content.decode()
rows, note = history(page, gold)
assert len(rows) == 50 and note
assert (rows[0][0][:10], rows[0][1]) == ("2026-11-20", "USD 150 Elle") and rows[-1][0][:10] == "2026-10-02"
assert history(page, eur) == ([["2026-12-20 Kayıt: 2026-12-20 15:00", "USD 1.1 Elle", "Etkin"]], False)
with CaptureQueriesContext(connection) as after:
    price_list(owner, clock=clock)
assert len(after) == len(before), (len(before), len(after))

# A replaced row stays "Düzeltildi" even when its correction falls outside the fifty shown rows.
u = User.objects.create_user("edge@example.invalid", password)
make_account(u, "Altın", "gold", "1")
edge = asset_for(u, "gold")
save(u, edge, "10", first, at(2026, 12, 20, 12, 0))
save(u, edge, "11", first, at(2026, 12, 20, 11, 0))  # recorded with an earlier clock
for number in range(1, 50):
    save(u, edge, "12", first + timedelta(days=number))
rows, note = history(signed_in(u).get("/fiyatlar/").content.decode(), edge)
assert note and rows[-1] == ["2026-10-01 Kayıt: 2026-12-20 15:00", "USD 10 Elle", "Düzeltildi Fiyat düzeltmesi"]
''')
