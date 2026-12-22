"""TASK-044: single-unit accounts, reporting currencies, movements by unit and first-run onboarding (TC-078)."""

SETUP = r'''
import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch
from uuid import UUID, uuid4, uuid5

import django
django.setup()
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client
from django.test.utils import setup_test_environment

from finance_tracker.finance_rules import Attribution, AttributionStatus, local_date
from finance_tracker.django_app.models import (
    ACCOUNT_UNITS, Account, Asset, BalanceObservation, HoldingObservation,
    SavingsMovement, UpdateBatch, UserSettings,
)
from finance_tracker.django_app.services import (
    BalanceChange, CreationError, CurrencyLockedError, HoldingChange,
    MovementChange, UpdateError, capture_snapshots, compare_snapshots, complete_onboarding,
    create_savings_account, get_or_create_asset, net_contributions,
    record_account_update, record_balance_update, recorded_accounts,
    set_reporting_currency,
)

setup_test_environment()
User = get_user_model()
password = secrets.token_urlsafe(24)
owner = User.objects.create_user("owner@example.invalid", password)
other = User.objects.create_user("other@example.invalid", password)
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
TODAY = NOW.date()
YESTERDAY = TODAY - timedelta(days=1)
clock = lambda: NOW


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
        UserSettings.objects.count(),
        Account.objects.count(),
        UpdateBatch.objects.count(),
        BalanceObservation.objects.count(),
        HoldingObservation.objects.count(),
        Asset.objects.count(),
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


def csrf(browser, path):
    response = browser.get(path)
    assert response.status_code == 200, (path, response.status_code)
    return re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', response.content.decode())[1], response
'''


def test_each_unit_opens_with_exact_precision_and_default_usd_settings(run_django, migrated_prototype):
    run_django(SETUP + r'''
assert ACCOUNT_UNITS == {"TRY": "TL", "USD": "USD", "EUR": "EUR", "gold": "Gram altın"}

# Opening a gold account first creates USD UserSettings (not gold) and writes only a HoldingObservation.
gold_key = uuid4()
gold_res = create_savings_account(
    owner, name="Altın", unit="gold", opening_balance="0.12345678",
    submission_key=gold_key, clock=clock,
)
assert gold_res.created and gold_res.account.unit == "gold"
settings = UserSettings.objects.get(owner=owner)
assert (settings.reporting_currency, settings.minor_unit_scale) == ("USD", 2)
assert not BalanceObservation.objects.filter(account=gold_res.account).exists()
gold_obs = HoldingObservation.objects.get(account=gold_res.account)
assert gold_obs.quantity == Decimal("0.12345678")
assert (gold_obs.asset.kind, gold_obs.asset.currency, gold_obs.asset.unit, gold_obs.asset.karat) == ("gold", "", "gram", 0)
# Replay of non-reporting opening returns same account without duplicate.
gold_replay = create_savings_account(
    owner, name="Altın", unit="gold", opening_balance="0.12345678",
    submission_key=gold_key, clock=clock,
)
assert not gold_replay.created and gold_replay.account.pk == gold_res.account.pk

# USD account (reporting currency) gets BalanceObservation and no HoldingObservation.
usd_res = create_savings_account(
    owner, name="Dolar", unit="USD", opening_balance="100.25",
    submission_key=uuid4(), clock=clock,
)
assert usd_res.account.unit == "USD"
assert BalanceObservation.objects.get(account=usd_res.account).cash_minor == 10025
assert not HoldingObservation.objects.filter(account=usd_res.account).exists()

# EUR and TRY accounts get one HoldingObservation of their currency asset and no cash observation.
for code, amount in (("EUR", "250.50"), ("TRY", "1500.00")):
    res = create_savings_account(
        owner, name=f"Hesap {code}", unit=code, opening_balance=amount,
        submission_key=uuid4(), clock=clock,
    )
    assert res.account.unit == code
    assert not BalanceObservation.objects.filter(account=res.account).exists()
    h = HoldingObservation.objects.get(account=res.account)
    assert h.quantity == Decimal(amount)
    assert (h.asset.kind, h.asset.currency, h.asset.unit, h.asset.karat) == ("currency", code, "", 0)

# Excess precision, negatives and floats are refused without writing anything.
before = counts()
for unit, bad in (
    ("USD", "1.234"), ("USD", "1.230"), ("USD", "-1"), ("USD", 1.5),
    ("EUR", "1.234"), ("EUR", "1.230"), ("EUR", "-0.01"), ("EUR", 2.5),
    ("TRY", "1.234"), ("TRY", "-10"),
    ("gold", "0.123456789"), ("gold", "-0.1"), ("gold", 0.5),
    ("GBP", "10.00"), ("", "10.00"),
):
    rejects(
        lambda u=unit, b=bad: create_savings_account(
            owner, name="Bad", unit=u, opening_balance=b, submission_key=uuid4(), clock=clock,
        ),
        exc=ValueError,
    )
assert counts() == before

# DB check constraint rejects unknown Account.unit.
try:
    with transaction.atomic():
        Account.objects.create(
            owner=owner, name="BadUnit", normalized_name="badunit",
            unit="GBP", created_at=NOW,
        )
except IntegrityError as error:
    assert "account_known_unit" in str(error), str(error)
else:
    raise AssertionError("Unknown unit accepted by DB")
''')


def test_old_usd_opening_fingerprint_literal_still_replays(run_django, migrated_prototype):
    run_django(SETUP + r'''
# Literal SHA-256 of canonical TASK-004A1 payload: ["Legacy USD","USD",2,12345]
literal_fp = hashlib.sha256(b'["Legacy USD","USD",2,12345]').hexdigest()
key = UUID("11111111-2222-3333-4444-555555555555")
UserSettings.objects.create(owner=owner, reporting_currency="USD", minor_unit_scale=2)
batch = UpdateBatch.objects.create(owner=owner, submission_key=key, fingerprint=literal_fp, recorded_at=NOW)
acc = Account.objects.create(
    owner=owner, name="Legacy USD", normalized_name="legacy usd",
    kind="savings", unit="USD", created_at=NOW,
)
BalanceObservation.objects.create(
    owner=owner, account=acc, batch=batch, cash_minor=12345, effective_date=TODAY, recorded_at=NOW,
)

replayed = create_savings_account(
    owner, name="Legacy USD", unit="USD", opening_balance="123.45",
    submission_key=key, clock=clock,
)
assert not replayed.created and replayed.account.pk == acc.pk
assert Account.objects.count() == 1 and UpdateBatch.objects.count() == 1
''')


def test_service_refusals_enforce_single_unit_and_write_nothing(run_django, migrated_prototype):
    run_django(SETUP + r'''
usd = create_savings_account(owner, name="USD", unit="USD", opening_balance="100.00", submission_key=uuid4(), clock=clock).account
eur = create_savings_account(owner, name="EUR", unit="EUR", opening_balance="50.00", submission_key=uuid4(), clock=clock).account
gold = create_savings_account(owner, name="Gold", unit="gold", opening_balance="2.0", submission_key=uuid4(), clock=clock).account
gold2 = create_savings_account(owner, name="Gold 2", unit="gold", opening_balance="1.0", submission_key=uuid4(), clock=clock).account

eur_asset = Asset.objects.get(owner=owner, kind="currency", currency="EUR")
gold_asset = Asset.objects.get(owner=owner, kind="gold", unit="gram", karat=0)
try_asset = get_or_create_asset(owner, kind="currency", currency="TRY")
# Legacy coin asset created directly in DB (DB check constraint stays compatible for legacy rows).
legacy_coin = Asset.objects.create(owner=owner, kind="gold", currency="", unit="ceyrek", karat=22)

before = counts()

# 1. Cash on a non-reporting account is refused.
rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(eur.pk, 1, "60.00", YESTERDAY)], submission_key=uuid4(), clock=clock,
))
rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(gold.pk, 1, "10.00", YESTERDAY)], submission_key=uuid4(), clock=clock,
))

# 2. Foreign asset on any account is refused (including any holding on reporting-currency account).
rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(usd.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "1"),))],
    submission_key=uuid4(), clock=clock,
))
rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(eur.pk, 1, None, YESTERDAY, "", (HoldingChange(try_asset.pk, "10"),))],
    submission_key=uuid4(), clock=clock,
))
rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(eur_asset.pk, "10"),))],
    submission_key=uuid4(), clock=clock,
))

# 3. Coin or karat asset is refused by get_or_create_asset AND by record_balance_update (even if legacy row exists).
for bad_asset in (
    {"kind": "gold", "unit": "ceyrek", "karat": 22},
    {"kind": "gold", "unit": "yarim", "karat": 22},
    {"kind": "gold", "unit": "tam", "karat": 24},
    {"kind": "gold", "unit": "gram", "karat": 22},
):
    rejects(lambda a=bad_asset: get_or_create_asset(owner, **a))
rejects(lambda: record_balance_update(
    owner, changes=[BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(legacy_coin.pk, "1"),))],
    submission_key=uuid4(), clock=clock,
))

# 4. Transfer to a different-unit account is refused.
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(usd.pk, 1, "90.00", YESTERDAY,
                           movement=MovementChange("internal_out", "10.00", counter_account_id=eur.pk))],
    submission_key=uuid4(), clock=clock,
))
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "1.5"),),
                           movement=MovementChange("internal_out", "0.5", counter_account_id=usd.pk))],
    submission_key=uuid4(), clock=clock,
))

# 5. Movement amount with wrong precision for the unit is refused.
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(usd.pk, 1, "90.00", YESTERDAY,
                           movement=MovementChange("withdrawal", "10.005"))],
    submission_key=uuid4(), clock=clock,
))
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(eur.pk, 1, None, YESTERDAY, "", (HoldingChange(eur_asset.pk, "60.00"),),
                           movement=MovementChange("contribution", "10.005"))],
    submission_key=uuid4(), clock=clock,
))
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(eur.pk, 1, None, YESTERDAY, "", (HoldingChange(eur_asset.pk, "60.001"),))],
    submission_key=uuid4(), clock=clock,
))
rejects(lambda: record_balance_update(
    owner,
    changes=[BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "2.5"),),
                           movement=MovementChange("contribution", "0.123456789"))],
    submission_key=uuid4(), clock=clock,
))

# 6. Reporting currency restriction: set_reporting_currency accepts only TRY, USD, EUR.
other_owner = User.objects.create_user("fx@example.invalid", password)
for bad_code in ("GBP", "JPY", "KWD", "gold", ""):
    rejects(lambda c=bad_code: set_reporting_currency(other_owner, c), exc=ValueError)

assert counts() == before

# Same-unit gold transfer and 8-decimal gold contribution succeed.
res = record_balance_update(
    owner,
    changes=[BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "1.5"),),
                           movement=MovementChange("internal_out", "0.50000001", counter_account_id=gold2.pk))],
    submission_key=uuid4(), clock=clock,
)
assert res.created and len(res.holdings) == 1 and len(res.movements) == 1
assert res.movements[0].amount == Decimal("0.50000001")
''')


def test_net_contributions_returns_none_with_gold_movement_and_int_otherwise(run_django, migrated_prototype):
    run_django(SETUP + r'''
usd = create_savings_account(owner, name="USD", unit="USD", opening_balance="100.00", submission_key=uuid4(), clock=clock).account
gold = create_savings_account(owner, name="Gold", unit="gold", opening_balance="1.0", submission_key=uuid4(), clock=clock).account
gold_asset = Asset.objects.get(owner=owner, kind="gold", unit="gram", karat=0)

record_balance_update(
    owner,
    changes=[BalanceChange(usd.pk, 1, "125.00", YESTERDAY, movement=MovementChange("contribution", "25.00"))],
    submission_key=uuid4(), clock=clock,
)
net = net_contributions(owner, start=TODAY - timedelta(days=2), end=TODAY)
assert net == 2500 and type(net) is int

record_balance_update(
    owner,
    changes=[BalanceChange(gold.pk, 1, None, YESTERDAY, "", (HoldingChange(gold_asset.pk, "1.5"),),
                           movement=MovementChange("contribution", "0.5"))],
    submission_key=uuid4(), clock=clock,
)
assert net_contributions(owner, start=TODAY - timedelta(days=2), end=TODAY) is None
next_day = lambda: clock() + timedelta(days=1)
capture_snapshots(owner, clock=clock); capture_snapshots(owner, clock=next_day)
attr = compare_snapshots(owner, start=TODAY, end=TODAY + timedelta(days=1), clock=next_day)["attribution"]
assert attr == Attribution(AttributionStatus.UNKNOWN, None)
''')


def test_onboarding_login_redirect_skip_save_replay_isolation_and_permissions(run_django, migrated_prototype):
    run_django(WEB + r'''
# 1. Unset owner (no UserSettings) redirects to /baslangic/ after login.
anon = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
token, _ = csrf(anon, "/login/")
resp = anon.post("/login/", {"username": owner.email, "password": password, "csrfmiddlewaretoken": token})
assert resp.status_code == 302 and resp.url == "/baslangic/"

# Anonymous GET /baslangic/ redirects to login.
assert Client(HTTP_HOST="127.0.0.1").get("/baslangic/").url.startswith("/login/?next=/baslangic/")

# Staff / Admin are refused (403).
admin = User.objects.create_user("admin@example.invalid", password, is_staff=True)
admin_client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
admin_client.force_login(admin)
assert admin_client.get("/baslangic/").status_code == 403
assert admin_client.post("/baslangic/", {"csrfmiddlewaretoken": csrf(admin_client, "/login/")[0]}).status_code == 403

# 2. GET /baslangic/ has USD preselected and no "(USD)" suffix.
token, page = csrf(client, "/baslangic/")
html = page.content.decode()
assert 'value="USD" selected' in html
assert "(USD)" not in html
assert "Şimdilik atla" in html
key = re.search(r'name="submission_key" value="([^"]+)"', html)[1]

# Empty Accounts page links to /baslangic/ while the owner has no account.
empty_accounts_html = client.get("/accounts/").content.decode()
assert 'href="/baslangic/"' in empty_accounts_html

# 3. Invalid amount writes nothing and keeps input.
bad = client.post("/baslangic/", {
    "csrfmiddlewaretoken": token,
    "reporting_currency": "TRY",
    "amount_TRY": "1000.00",
    "amount_USD": "1.234",
    "amount_EUR": "250.00",
    "amount_gold": "0.5",
    "submission_key": key,
})
assert bad.status_code == 200
assert "amount_USD" in bad.context["form"].errors
assert bad.context["form"]["reporting_currency"].value() == "TRY"
assert bad.context["form"]["amount_TRY"].value() == "1000.00"
assert bad.context["form"]["amount_USD"].value() == "1.234"
assert bad.context["form"]["amount_gold"].value() == "0.5"
assert not UserSettings.objects.filter(owner=owner).exists()
assert not Account.objects.filter(owner=owner).exists()

# 4. Simulated mid-save failure rolls back atomically (no UserSettings, no partial accounts).
real_create = BalanceObservation.objects.create
def boom(**kwargs):
    raise RuntimeError("injected onboarding failure")
with patch.object(HoldingObservation.objects, "create", side_effect=boom):
    try:
        complete_onboarding(
            owner,
            reporting_currency="TRY",
            amounts={"TRY": "1000.00", "EUR": "250.00", "gold": "0.5"},
            submission_key=uuid4(),
            clock=clock,
        )
    except RuntimeError:
        pass
    else:
        raise AssertionError("Expected injected failure")
assert not UserSettings.objects.filter(owner=owner).exists()
assert not Account.objects.filter(owner=owner).exists()
assert not BalanceObservation.objects.exists() and not HoldingObservation.objects.exists()

# 5. Save with TRY and three amounts creates exactly those accounts atomically, and currency is TRY.
save_data = {
    "csrfmiddlewaretoken": token,
    "reporting_currency": "TRY",
    "amount_TRY": "1000.00",
    "amount_USD": "",
    "amount_EUR": "250",
    "amount_gold": "0.5",
    "submission_key": key,
}
saved = client.post("/baslangic/", save_data)
assert saved.status_code == 302 and saved.url == "/"
assert UserSettings.objects.get(owner=owner).reporting_currency == "TRY"
created_accounts = {a.unit: a for a in Account.objects.filter(owner=owner)}
assert set(created_accounts) == {"TRY", "EUR", "gold"}
assert created_accounts["TRY"].name == "TL hesabı"
assert created_accounts["EUR"].name == "Euro hesabı"
assert created_accounts["gold"].name == "Altın hesabı"
assert BalanceObservation.objects.get(account=created_accounts["TRY"]).cash_minor == 100000
assert HoldingObservation.objects.get(account=created_accounts["EUR"]).quantity == Decimal("250.00")
assert HoldingObservation.objects.get(account=created_accounts["gold"]).quantity == Decimal("0.5")

# 6. Replayed POST creates no duplicates.
replay = client.post("/baslangic/", save_data)
assert replay.status_code == 302 and replay.url == "/"
assert Account.objects.filter(owner=owner).count() == 3

# 7. Once owner has accounts, GET /baslangic/ redirects to dashboard and Accounts hides the link.
assert client.get("/baslangic/").status_code == 302 and client.get("/baslangic/").url == "/"
assert 'href="/baslangic/"' not in client.get("/accounts/").content.decode()

# Set owner redirects to / after login (not /baslangic/).
relogin = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
token2, _ = csrf(relogin, "/login/")
resp2 = relogin.post("/login/", {"username": owner.email, "password": password, "csrfmiddlewaretoken": token2})
assert resp2.status_code == 302 and resp2.url == "/"

# 8. Another user's state is unaffected; skip creates USD settings and redirects to /.
assert not UserSettings.objects.filter(owner=other).exists()
assert not Account.objects.filter(owner=other).exists()
other_client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
other_client.force_login(other)
skip_token, _ = csrf(other_client, "/baslangic/")
skipped = other_client.post("/baslangic/", {"csrfmiddlewaretoken": skip_token, "action": "skip"})
assert skipped.status_code == 302 and skipped.url == "/"
assert UserSettings.objects.get(owner=other).reporting_currency == "USD"
# After skipping, login goes to / (UserSettings exists), and /baslangic/ is still reachable while 0 accounts.
assert other_client.get("/baslangic/").status_code == 200
other_login = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
otok, _ = csrf(other_login, "/login/")
assert other_login.post("/login/", {"username": other.email, "password": password, "csrfmiddlewaretoken": otok}).url == "/"
# Once other opens an account, GET /baslangic/ redirects to /.
create_savings_account(other, name="Other USD", unit="USD", opening_balance="5.00", submission_key=uuid4(), clock=clock)
assert other_client.get("/baslangic/").status_code == 302 and other_client.get("/baslangic/").url == "/"
''')


def test_web_creation_update_overview_and_no_usd_suffix(run_django, migrated_prototype):
    run_django(WEB + r'''
from pathlib import Path
import finance_tracker.django_app as app_pkg
assert not (Path(app_pkg.__file__).resolve().parent / "static/prototype/holdings.js").exists()

# Creation form has required unit select, "Başlangıç tutarı", and no "(USD)".
token, create_page = csrf(client, "/accounts/create/")
create_html = create_page.content.decode()
assert "(USD)" not in create_html
assert "Başlangıç tutarı" in create_html
assert 'name="unit"' in create_html
for label in ("TL", "USD", "EUR", "Gram altın"):
    assert label in create_html, label

# Create one USD (reporting) account and one gold account via web form.
res1 = client.post("/accounts/create/", {
    "csrfmiddlewaretoken": token,
    "name": "Nakit USD", "kind": "savings", "unit": "USD",
    "opening_balance": "100.00", "submission_key": str(uuid4()),
})
assert res1.status_code == 302
token, _ = csrf(client, "/accounts/create/")
res2 = client.post("/accounts/create/", {
    "csrfmiddlewaretoken": token,
    "name": "Altın Kumbara", "kind": "savings", "unit": "gold",
    "opening_balance": "0.5", "submission_key": str(uuid4()),
})
assert res2.status_code == 302
usd_acc = Account.objects.get(owner=owner, unit="USD")
gold_acc = Account.objects.get(owner=owner, unit="gold")

# Accounts and Overview show USD in total, gold as "0.5 Gram altın", total incomplete.
accounts_html = client.get("/accounts/").content.decode()
assert "USD 100.00" in accounts_html and "0.5 Gram altın" in accounts_html
assert "Açılış bakiyesi mevcut değil" not in accounts_html
assert "Hesap ayrıntıları" in accounts_html and ">Güncelle<" not in accounts_html
dash_res = client.get("/")
dash_html = dash_res.content.decode()
assert not dash_res.context["total_complete"] and dash_res.context["cash_complete"]
assert "100.00" in dash_html and "0.5 Gram altın" in dash_html and "Eksik" in dash_html

# AccountUpdateForm is removed.
from finance_tracker.django_app import forms as app_forms
assert not hasattr(app_forms, "AccountUpdateForm")

# Removed /accounts/<pk>/guncelle/ returns 404.
assert client.get(f"/accounts/{gold_acc.pk}/guncelle/").status_code == 404
assert client.get(f"/accounts/{usd_acc.pk}/guncelle/").status_code == 404

# Account detail page for gold account: heading with unit, recorded value, no old balance form, no "(USD)", no holdings.js.
utok, gold_page = csrf(client, f"/accounts/{gold_acc.pk}/")
gold_html = gold_page.content.decode()
assert "(USD)" not in gold_html and "holdings.js" not in gold_html
assert "Birim: Gram altın" in gold_html and "0.5 Gram altın" in gold_html
assert "Hesap adını değiştir" in gold_html and "Hesabı arşivle" in gold_html and "Akış" in gold_html
for gone in (
    "Yeni bakiye", "Güncellemeyi kaydet", "· Güncelle", "Hesabı güncelle",
    'name="balance"', 'name="effective_date"', 'name="reason"',
    f'action="/accounts/{gold_acc.pk}/guncelle/"',
    "asset_1", "karat_1", "mode_1", "quantity_1", 'name="cash"', "Üstüne ekle", "Yeni toplam",
):
    assert gone not in gold_html, gone

# POST carrying old balance/holding fields to /accounts/<pk>/ writes nothing.
before = counts()
post_gold = client.post(f"/accounts/{gold_acc.pk}/", {
    "csrfmiddlewaretoken": utok,
    "effective_date": YESTERDAY.isoformat(),
    "balance": "1.25000001",
    "reason": "",
    "expected_version": "1",
    "submission_key": str(uuid4()),
    "asset_1": "currency:EUR",
    "mode_1": "add",
    "quantity_1": "99",
})
assert post_gold.status_code == 200
assert counts() == before and Account.objects.get(pk=gold_acc.pk).version == 1

# Account detail page for USD (reporting) account has no old balance form and rejects old fields without writing.
utok2, usd_page = csrf(client, f"/accounts/{usd_acc.pk}/")
usd_html = usd_page.content.decode()
assert "(USD)" not in usd_html and "holdings.js" not in usd_html
assert "Birim: USD" in usd_html and "USD 100.00" in usd_html
for gone in ("Yeni bakiye", "Güncellemeyi kaydet", 'name="balance"', 'name="effective_date"', 'name="reason"'):
    assert gone not in usd_html, gone
post_usd = client.post(f"/accounts/{usd_acc.pk}/", {
    "csrfmiddlewaretoken": utok2,
    "effective_date": YESTERDAY.isoformat(),
    "balance": "150.75",
    "reason": "",
    "expected_version": "1",
    "submission_key": str(uuid4()),
})
assert post_usd.status_code == 200
assert counts() == before and Account.objects.get(pk=usd_acc.pk).version == 1
''')


def test_service_updates_gold_eur_and_reporting_accounts_exact(run_django, migrated_prototype):
    run_django(SETUP + r'''
usd_acc = create_savings_account(
    owner, name="Nakit USD", unit="USD", opening_balance="100.00",
    submission_key=uuid4(), clock=clock,
).account
eur_acc = create_savings_account(
    owner, name="Euro Kasa", unit="EUR", opening_balance="50.00",
    submission_key=uuid4(), clock=clock,
).account
gold_acc = create_savings_account(
    owner, name="Altın Kumbara", unit="gold", opening_balance="0.5",
    submission_key=uuid4(), clock=clock,
).account

# 1. Gold account updates to 8 decimals via record_account_update and replays with same key.
gold_key = uuid4()
gold_res = record_account_update(
    owner, account_id=gold_acc.pk, expected_version=1, effective_date=YESTERDAY,
    submission_key=gold_key, holdings=[({"kind": "gold", "unit": "gram"}, "1.25000001")], clock=clock,
)
assert gold_res.created and gold_res.holdings[0].quantity == Decimal("1.25000001")
assert not record_account_update(
    owner, account_id=gold_acc.pk, expected_version=1, effective_date=YESTERDAY,
    submission_key=gold_key, holdings=[({"kind": "gold", "unit": "gram"}, "1.25000001")], clock=clock,
).created
assert HoldingObservation.objects.filter(account=gold_acc).count() == 2
assert not BalanceObservation.objects.filter(account=gold_acc).exists()

# 2. EUR (non-reporting) account updates with 2 decimals via record_account_update and refuses bad precision/format.
eur_res = record_account_update(
    owner, account_id=eur_acc.pk, expected_version=1, effective_date=YESTERDAY,
    submission_key=uuid4(), holdings=[({"kind": "currency", "currency": "EUR"}, "250.75")], clock=clock,
)
assert eur_res.created and eur_res.holdings[0].quantity == Decimal("250.75")
assert not BalanceObservation.objects.filter(account=eur_acc).exists()
before_eur = counts()
for bad in ("", "250,75", "250.755", "-1"):
    rejects(lambda b=bad: record_account_update(
        owner, account_id=eur_acc.pk, expected_version=2, effective_date=YESTERDAY,
        submission_key=uuid4(), reason="bad",
        holdings=[({"kind": "currency", "currency": "EUR"}, b)], clock=clock,
    ), code="invalid")
assert counts() == before_eur

# 3. Reporting-currency USD account updates cash via record_account_update, refuses bad text, requires same-date reason.
usd_res = record_account_update(
    owner, account_id=usd_acc.pk, expected_version=1, effective_date=YESTERDAY,
    submission_key=uuid4(), amount="150.75", clock=clock,
)
assert usd_res.created and usd_res.observations[0].cash_minor == 15075
assert not HoldingObservation.objects.filter(account=usd_acc).exists()
before_usd = counts()
for bad in ("", "1,5", "1.234", "-1"):
    rejects(lambda b=bad: record_account_update(
        owner, account_id=usd_acc.pk, expected_version=2, effective_date=TODAY,
        submission_key=uuid4(), amount=b, reason="fix", clock=clock,
    ), code="invalid")
rejects(lambda: record_account_update(
    owner, account_id=usd_acc.pk, expected_version=2, effective_date=TODAY,
    submission_key=uuid4(), amount="160.00", clock=clock,
), code="reason_required")
assert counts() == before_usd
usd_corr = record_account_update(
    owner, account_id=usd_acc.pk, expected_version=2, effective_date=TODAY,
    submission_key=uuid4(), amount="160.00", reason="fix", clock=clock,
)
assert usd_corr.created and usd_corr.observations[0].cash_minor == 16000

# 4. Non-USD reporting currency (TRY) updates cash via record_account_update.
set_reporting_currency(other, "TRY")
try_acc = create_savings_account(
    other, name="TL Ana", unit="TRY", opening_balance="500.00",
    submission_key=uuid4(), clock=clock,
).account
try_res = record_account_update(
    other, account_id=try_acc.pk, expected_version=1, effective_date=YESTERDAY,
    submission_key=uuid4(), amount="1250.50", clock=clock,
)
assert try_res.created and try_res.observations[0].cash_minor == 125050
assert not HoldingObservation.objects.filter(account=try_acc).exists()
''')


def test_onboarding_duplicate_name_and_unit_error_do_not_500(run_django, migrated_prototype):
    run_django(WEB + r'''
from finance_tracker.django_app import services

# 1. Existing "TL hesabı" with TRY settings and a fresh submission key must render 200 with visible error, not 500.
set_reporting_currency(owner, "TRY")
create_savings_account(
    owner, name="TL hesabı", unit="TRY", opening_balance="100.00",
    submission_key=uuid4(), clock=clock,
)
before = counts()
# Grab a CSRF token from /accounts/create/ (GET /baslangic/ redirects once owner has an account).
token, _ = csrf(client, "/accounts/create/")
dup = client.post("/baslangic/", {
    "csrfmiddlewaretoken": token,
    "reporting_currency": "TRY",
    "amount_TRY": "200.00",
    "amount_USD": "",
    "amount_EUR": "50.00",
    "amount_gold": "",
    "submission_key": str(uuid4()),
})
assert dup.status_code == 200
assert "amount_TRY" in dup.context["form"].errors
assert "Bu adla bir hesabınız zaten var" in dup.content.decode()
assert dup.context["form"]["amount_TRY"].value() == "200.00"
assert dup.context["form"]["amount_EUR"].value() == "50.00"
assert counts() == before

# 2. A CreationError with field="unit" from create_savings_account maps to amount_<unit> (no 500).
with patch.object(services, "create_savings_account", side_effect=CreationError("Birim reddedildi.", "unit")):
    unit_err = client.post("/baslangic/", {
        "csrfmiddlewaretoken": token,
        "reporting_currency": "TRY",
        "amount_TRY": "",
        "amount_USD": "",
        "amount_EUR": "75.00",
        "amount_gold": "",
        "submission_key": str(uuid4()),
    })
assert unit_err.status_code == 200
assert "amount_EUR" in unit_err.context["form"].errors
assert "Birim reddedildi." in unit_err.content.decode()
assert counts() == before
''')


def test_onboarding_skip_race_redirects_on_currency_locked(run_django, migrated_prototype):
    run_django(WEB + r'''
from finance_tracker.django_app import services, views

# TRY settings, 0 accounts when has_accounts runs, then an account is created before set_reporting_currency.
set_reporting_currency(other, "TRY")
other_client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
other_client.force_login(other)
skip_token, _ = csrf(other_client, "/baslangic/")
real_set_currency = services.set_reporting_currency

def race_create_then_set(user, currency):
    create_savings_account(
        user, name="Yarış hesabı", unit="TRY", opening_balance="10.00",
        submission_key=uuid4(), clock=clock,
    )
    return real_set_currency(user, currency)

with patch.object(views, "set_reporting_currency", side_effect=race_create_then_set):
    skipped = other_client.post("/baslangic/", {"csrfmiddlewaretoken": skip_token, "action": "skip"})
assert skipped.status_code == 302 and skipped.url == "/"
assert UserSettings.objects.get(owner=other).reporting_currency == "TRY"
assert Account.objects.filter(owner=other, name="Yarış hesabı").exists()
''')
