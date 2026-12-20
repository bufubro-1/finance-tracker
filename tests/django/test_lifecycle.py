"""TASK-004B: account rename, archive/unarchive, and observation revision history (SQLite)."""

SETUP = r'''
import re, secrets
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
import django
django.setup()
from django.contrib.auth import get_user_model
from django.test import Client
from django.test.utils import setup_test_environment
from finance_tracker.finance_rules import local_date
from finance_tracker.django_app.models import (
    Account, Asset, BalanceObservation, HoldingObservation, UpdateBatch)
from finance_tracker.django_app.services import (
    BalanceChange, CreationError, UpdateError, account_history,
    create_savings_account, record_account_update,
    record_balance_update, recorded_accounts, rename_account, set_account_archived)
setup_test_environment()
User = get_user_model()
owner = User.objects.create_user("owner@example.invalid", secrets.token_urlsafe(24))
other = User.objects.create_user("other@example.invalid", secrets.token_urlsafe(24))
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
TODAY = NOW.date()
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
        effective_date=day or TODAY, submission_key=key or uuid4(), amount=amount,
        reason=reason, holdings=holdings, clock=clock)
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
NOW = datetime.now(timezone.utc)
TODAY = local_date(NOW, "Europe/Istanbul")
YESTERDAY = TODAY - timedelta(days=1)
clock = lambda: NOW
client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
client.force_login(owner)
def update_path(acc):
    return f"/accounts/{acc.pk}/"
def rename_path(acc):
    return f"/accounts/{acc.pk}/ad/"
def archive_path(acc):
    return f"/accounts/{acc.pk}/arsiv/"
def csrf_from(path):
    response = client.get(path)
    assert response.status_code == 200
    html = response.content.decode()
    return re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)[1], html
'''


def test_rename_success_keeps_history_and_bumps_version(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Initial")
update(acc, amount="25.00", day=YESTERDAY)
before_counts = counts()
before_history = account_history(owner, acc.pk)
renamed = rename_account(owner, account_id=acc.pk, expected_version=2, name="  Ｓｅｃｏｎｄ  ")
assert renamed.name == "Second" and renamed.normalized_name == "second" and renamed.version == 3
assert counts() == before_counts
assert account_history(owner, acc.pk) == before_history
# Case-only change on the same account is allowed and bumps version without colliding with itself.
recased = rename_account(owner, account_id=acc.pk, expected_version=3, name="SECOND")
assert recased.name == "SECOND" and recased.normalized_name == "second" and recased.version == 4
# Exact unchanged name with matching version writes nothing.
same = rename_account(owner, account_id=acc.pk, expected_version=4, name="SECOND")
assert same.version == 4
''')


def test_rename_failures_duplicate_foreign_stale_archived(run_django, migrated_prototype):
    run_django(SETUP + r'''
first = account(name="Birikim")
second = account(name="Yatırım")
theirs = account(other, name="Foreign")
rejects(lambda: rename_account(owner, account_id=second.pk, expected_version=1, name="  ＢＩＲＩＫＩＭ  "),
        code="duplicate", text="Bu adla bir hesabınız zaten var")
rejects(lambda: rename_account(owner, account_id=second.pk, expected_version=1, name="birikim"),
        code="duplicate", text="Bu adla bir hesabınız zaten var")
e1 = rejects(lambda: rename_account(owner, account_id=theirs.pk, expected_version=1, name="Stolen"), code="not_found")
e2 = rejects(lambda: rename_account(owner, account_id=10**9, expected_version=1, name="Missing"), code="not_found")
assert str(e1) == str(e2)
update(second, amount="15.00", day=YESTERDAY)  # version -> 2
rejects(lambda: rename_account(owner, account_id=second.pk, expected_version=1, name="NewName"),
        code="stale", text="değişti")
for bad_name in ("", "   ", "a" * 101, "bad\x00name", "bad\u200bname"):
    rejects(lambda: rename_account(owner, account_id=second.pk, expected_version=2, name=bad_name), code="invalid")
rejects(lambda: rename_account(owner, account_id=second.pk, expected_version=0, name="Valid"), code="invalid")
set_account_archived(owner, account_id=second.pk, expected_version=2, archived=True, clock=clock)
rejects(lambda: rename_account(owner, account_id=second.pk, expected_version=3, name="AfterArchive"), code="archived")
rejects(lambda: rename_account(owner, account_id=second.pk, expected_version=1, name="AfterArchive"), code="archived")
assert fresh(second).name == "Yatırım" and fresh(second).version == 3
''')


def test_rename_replay_succeeds_without_second_version_bump(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Original")
first = rename_account(owner, account_id=acc.pk, expected_version=1, name="Target")
assert first.version == 2 and first.name == "Target"
again = rename_account(owner, account_id=acc.pk, expected_version=1, name="  Target  ")
assert again.version == 2 and again.name == "Target"
for different in ("TARGET", "Different"):
    rejects(lambda: rename_account(owner, account_id=acc.pk, expected_version=1, name=different),
            code="stale", text="değişti")
assert fresh(acc).version == 2
''')


def test_archive_unarchive_round_trip_and_reserved_name(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="ReserveMe", amount="50.00")
update(acc, amount="60.00", day=YESTERDAY)
gold = account(name="GoldReserve", amount="1.5", unit="gold")
theirs = account(other, name="OtherAcc")
before_counts = counts()
rejects(lambda: set_account_archived(owner, account_id=theirs.pk, expected_version=1, archived=True, clock=clock),
        code="not_found")
archived = set_account_archived(owner, account_id=acc.pk, expected_version=2, archived=True, clock=clock)
assert archived.archived_at == NOW and archived.version == 3
assert counts() == before_counts
# Replay archive with the old version: no write, no version bump.
replayed = set_account_archived(owner, account_id=acc.pk, expected_version=2, archived=True,
                                clock=lambda: NOW + timedelta(hours=1))
assert replayed.version == 3 and replayed.archived_at == NOW
# Stale unarchive fails.
rejects(lambda: set_account_archived(owner, account_id=acc.pk, expected_version=2, archived=False, clock=clock),
        code="stale", text="değişti")
# Archived account's name stays reserved for the owner.
rejects(lambda: create_savings_account(owner, name="reserveme", unit="USD", opening_balance="1",
                                       submission_key=uuid4(), clock=clock), CreationError, text="zaten var")
# Unarchive restores the account cleanly and preserves history.
unarchived = set_account_archived(owner, account_id=acc.pk, expected_version=3, archived=False, clock=clock)
assert unarchived.archived_at is None and unarchived.version == 4
set_account_archived(owner, account_id=gold.pk, expected_version=1, archived=True, clock=clock)
set_account_archived(owner, account_id=gold.pk, expected_version=2, archived=False, clock=clock)
assert counts() == before_counts
replayed_unarchive = set_account_archived(owner, account_id=acc.pk, expected_version=3, archived=False, clock=clock)
assert replayed_unarchive.version == 4 and replayed_unarchive.archived_at is None
view = recorded_accounts(owner, clock=clock)
assert view["account_count"] == 2 and view["total_balance"] == "50.00"
gold_card = next(c for c in view["accounts"] if c["id"] == gold.pk)
assert gold_card["holdings"] == ["1.5 Gram altın"] and gold_card["unit_balance"] == "1.5 Gram altın"
assert view["archived"] == []
''')


def test_archived_account_excluded_from_totals_and_listed_in_archived(run_django, migrated_prototype):
    run_django(SETUP + r'''
active = account(name="Active", amount="100.00")
archived = account(name="Archived", amount="3", unit="gold", kind="investment")
set_account_archived(owner, account_id=archived.pk, expected_version=1, archived=True, clock=clock)
view = recorded_accounts(owner, clock=clock)
assert view["account_count"] == 1
assert [c["name"] for c in view["accounts"]] == ["Active"]
assert view["total_balance"] == "100.00" and view["total_complete"] and view["cash_complete"]
assert view["unpriced_holdings"] == []
assert [s["minor"] for s in view["chart"]["slices"]] == [10000]
assert view["chart"]["unknown"] == 0
assert view["archived"] == [{"id": archived.pk, "name": "Archived", "kind_label": "Yatırım", "unit_label": "Gram altın", "version": 2}]
# Active non-reporting account appears in unpriced_holdings while archived holdings stay excluded.
active_gold = account(name="ActiveGold", amount="1.5", unit="gold")
with_holding = recorded_accounts(owner, clock=clock)
assert with_holding["cash_complete"] and not with_holding["total_complete"]
assert with_holding["unpriced_holdings"] == ["1.5 Gram altın"]
# When all accounts are archived, totals are zero and archived still lists them.
set_account_archived(owner, account_id=active.pk, expected_version=1, archived=True, clock=clock)
set_account_archived(owner, account_id=active_gold.pk, expected_version=1, archived=True, clock=clock)
all_archived = recorded_accounts(owner, clock=clock)
assert all_archived["account_count"] == 0 and all_archived["accounts"] == []
assert all_archived["total_balance"] == "0.00" and all_archived["total_complete"] and all_archived["cash_complete"]
assert all_archived["unpriced_holdings"] == []
assert all_archived["archived"] == [
    {"id": active.pk, "name": "Active", "kind_label": "Birikim", "unit_label": "USD", "version": 2},
    {"id": active_gold.pk, "name": "ActiveGold", "kind_label": "Birikim", "unit_label": "Gram altın", "version": 2},
    {"id": archived.pk, "name": "Archived", "kind_label": "Yatırım", "unit_label": "Gram altın", "version": 2},
]
''')


def test_updates_to_archived_account_are_refused_and_write_nothing(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Closed", amount="10.00")
gold = account(name="ClosedGold", amount="2", unit="gold")
pre_key = uuid4()
pre = record_balance_update(owner, changes=[BalanceChange(acc.pk, 1, "20.00", YESTERDAY)],
                            submission_key=pre_key, clock=clock)
set_account_archived(owner, account_id=acc.pk, expected_version=2, archived=True, clock=clock)
set_account_archived(owner, account_id=gold.pk, expected_version=1, archived=True, clock=clock)
before = counts()
rejects(lambda: record_balance_update(owner, changes=[BalanceChange(acc.pk, 3, "30.00", YESTERDAY, "late")],
                                      submission_key=uuid4(), clock=clock), code="archived")
rejects(lambda: record_account_update(owner, account_id=gold.pk, expected_version=2, effective_date=TODAY,
                                      submission_key=uuid4(), holdings=[(GRAM, "1")], clock=clock), code="archived")
assert counts() == before and fresh(acc).version == 3 and fresh(gold).version == 2
# An already-committed submission key from before archiving still replays without writing.
replay = record_balance_update(owner, changes=[BalanceChange(acc.pk, 1, "20.00", YESTERDAY)],
                               submission_key=pre_key, clock=clock)
assert not replay.created and replay.batch.pk == pre.batch.pk
''')


def test_account_history_order_status_and_owner_scope(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Hist", amount="10.00")  # effective TODAY, recorded NOW
earlier_day = YESTERDAY - timedelta(days=1)
record_account_update(owner, account_id=acc.pk, expected_version=1, effective_date=earlier_day,
                      submission_key=uuid4(), amount="15.00", clock=lambda: NOW - timedelta(hours=3))
record_account_update(owner, account_id=acc.pk, expected_version=2, effective_date=YESTERDAY,
                      submission_key=uuid4(), amount="20.00", clock=lambda: NOW - timedelta(hours=2))
record_account_update(owner, account_id=acc.pk, expected_version=3, effective_date=YESTERDAY,
                      submission_key=uuid4(), amount="25.00", reason="düzeltme",
                      clock=lambda: NOW - timedelta(hours=1))
rows = account_history(owner, acc.pk)
assert [(r["effective_date"], r["value"], r["reason"], r["status"], r["superseded"]) for r in rows] == [
    (TODAY, "10.00", "", "Etkin", False),
    (YESTERDAY, "25.00", "düzeltme", "Etkin", False),
    (YESTERDAY, "20.00", "", "Düzeltildi", True),
    (earlier_day, "15.00", "", "Etkin", False),
]
gold = account(name="GoldHist", amount="2", unit="gold")
record_account_update(owner, account_id=gold.pk, expected_version=1, effective_date=TODAY,
                      submission_key=uuid4(), holdings=[(GRAM, "3.50")], reason="tartım hatası",
                      clock=lambda: NOW + timedelta(minutes=20))
gold_rows = account_history(owner, gold.pk)
assert [(r["effective_date"], r["value"], r["reason"], r["status"], r["superseded"]) for r in gold_rows] == [
    (TODAY, "3.5 Gram altın", "tartım hatası", "Etkin", False),
    (TODAY, "2 Gram altın", "", "Düzeltildi", True),
]
e1 = rejects(lambda: account_history(other, acc.pk), code="not_found")
e2 = rejects(lambda: account_history(owner, 10**9), code="not_found")
assert str(e1) == str(e2)
''')


def test_web_lifecycle_rename_archive_unarchive_history_and_404s(run_django, migrated_prototype):
    run_django(WEB + r'''
other_acc = account(name="Existing", amount="10.00")
theirs = account(other, name="Private")

# Renaming a never-updated account keeps "Açılış bakiyesi" on /accounts/.
token, _ = csrf_from(update_path(other_acc))
res = client.post(rename_path(other_acc), {"csrfmiddlewaretoken": token, "name": "PlainRenamed", "expected_version": "1"})
assert res.status_code == 302 and res.url == f"/accounts/{other_acc.pk}/?renamed=1"
detail_after = client.get(res.url).content.decode()
assert "Hesap adı güncellendi" in detail_after and "PlainRenamed" in detail_after
plain_html = client.get("/accounts/").content.decode()
assert "PlainRenamed" in plain_html
assert "Açılış bakiyesi" in plain_html and "Nakit bakiyesi" not in plain_html

acc = account(name="WebAcc", amount="40.00")
update(acc, amount="45.00", day=TODAY, reason="ilk düzeltme")
gold_acc = account(name="GoldWeb", amount="1", unit="gold")

token, html = csrf_from(update_path(acc))
assert "Akış" in html and "Yeni bakiye" not in html and 'name="balance"' not in html
assert f'action="{rename_path(acc)}"' in html
assert f'action="{archive_path(acc)}"' in html
assert "table-responsive" in html
assert "45.00" in html and "40.00" in html
assert "Açılış" in html and "Nakit" in html and "Düzeltildi" not in html

# Rename errors preserve input and write nothing.
bad_rename = client.post(rename_path(acc), {"csrfmiddlewaretoken": token, "name": "", "expected_version": "2"})
assert bad_rename.status_code == 200 and fresh(acc).name == "WebAcc"
dup_rename = client.post(rename_path(acc), {"csrfmiddlewaretoken": token, "name": "PlainRenamed", "expected_version": "2"})
dup_html = dup_rename.content.decode()
assert dup_rename.status_code == 200 and "Bu adla bir hesabınız zaten var" in dup_html
assert 'value="PlainRenamed"' in dup_html and fresh(acc).name == "WebAcc"

# Rename succeeds and redirects to the account page with renamed flag.
res = client.post(rename_path(acc), {"csrfmiddlewaretoken": token, "name": "RenamedWeb", "expected_version": "2"})
assert res.status_code == 302 and res.url == f"/accounts/{acc.pk}/?renamed=1"
page = client.get(res.url).content.decode()
assert "Hesap adı güncellendi" in page and "RenamedWeb" in page

# Rename with HTML characters escapes safely on the account page and in Arşiv.
token, _ = csrf_from(update_path(acc))
res = client.post(rename_path(acc), {"csrfmiddlewaretoken": token, "name": "<b>x</b>", "expected_version": "3"})
assert res.status_code == 302
escaped_update = client.get(update_path(acc)).content.decode()
assert "<b>x</b>" not in escaped_update and "&lt;b&gt;x&lt;/b&gt; hesap akışı" in escaped_update

# Archive succeeds, redirects to account page, removes from active list/dashboard, and shows in Arşiv section.
token, _ = csrf_from(update_path(acc))
res = client.post(archive_path(acc), {"csrfmiddlewaretoken": token, "archived": "1", "expected_version": "4"})
assert res.status_code == 302 and res.url == f"/accounts/{acc.pk}/?archived=1"
assert "Hesap arşivlendi" in client.get(res.url).content.decode()
assert client.post(archive_path(gold_acc), {"csrfmiddlewaretoken": token, "archived": "1", "expected_version": "1"}).status_code == 302
accounts_html = client.get("/accounts/").content.decode()
assert "Arşiv" in accounts_html and "Arşivden çıkar" in accounts_html
assert "Arşivlendi · Deneme hesabı · Birikim · USD" in accounts_html
assert "Arşivlendi · Deneme hesabı · Birikim · Gram altın" in accounts_html
assert "<b>x</b>" not in accounts_html and "&lt;b&gt;x&lt;/b&gt;" in accounts_html
assert "45.00" not in accounts_html and "1 Gram altın" not in accounts_html
assert "Fiyatı girilmemiş varlıklar" not in accounts_html
dash_html = client.get("/").content.decode()
assert "<b>x</b>" not in dash_html and "&lt;b&gt;x&lt;/b&gt;" not in dash_html and "45.00" not in dash_html
assert "1 Gram altın" not in dash_html and "Fiyatı girilmemiş varlıklar" not in dash_html

# Archiving the remaining active account shows the archived-only empty state.
assert client.post(archive_path(other_acc), {"csrfmiddlewaretoken": token, "archived": "1", "expected_version": "2"}).status_code == 302
all_archived_html = client.get("/accounts/").content.decode()
assert "Etkin hesap yok" in all_archived_html
assert "Tüm hesaplarınız arşivde. Aşağıdan arşivden çıkarabilir veya yeni bir hesap oluşturabilirsiniz." in all_archived_html
assert "Henüz kaydedilmiş hesap yok" not in all_archived_html

# Archived update page shows history and unarchive button, with no update or rename form.
archived_page = client.get(update_path(acc))
assert archived_page.status_code == 200 and "no-store" in archived_page["Cache-Control"]
archived_html = archived_page.content.decode()
assert "Arşivden çıkar" in archived_html and "45.00" in archived_html and "40.00" in archived_html
assert "Açılış" in archived_html and "Düzeltildi" not in archived_html
assert 'name="balance"' not in archived_html and rename_path(acc) not in archived_html
assert "holdings.js" not in archived_html

# Direct POST to rename an archived account or post money flow is refused without writing.
token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', archived_html)[1]
refused_rename = client.post(rename_path(acc), {"csrfmiddlewaretoken": token, "name": "Nope", "expected_version": "5"})
assert refused_rename.status_code == 200 and "arşiv" in refused_rename.content.decode().lower()
before_post = counts()
refused_update = client.post(update_path(acc), {
    "csrfmiddlewaretoken": token, "amount": "10.00", "direction": "add",
    "expected_version": "5", "submission_key": str(uuid4()),
})
assert refused_update.status_code == 200 and "arşiv" in refused_update.content.decode().lower()
assert counts() == before_post and fresh(acc).version == 5

# Unarchive from Arşiv restores to main list and redirects to account page.
token, accounts_html = csrf_from("/accounts/")
res = client.post(archive_path(acc), {"csrfmiddlewaretoken": token, "archived": "0", "expected_version": "5"})
assert res.status_code == 302 and res.url == f"/accounts/{acc.pk}/?unarchived=1"
restored_html = client.get(res.url).content.decode()
assert "Hesap arşivden çıkarıldı" in restored_html and "&lt;b&gt;x&lt;/b&gt;" in restored_html and "45.00" in restored_html

# Ownership, CSRF, and method guards.
token, _ = csrf_from(update_path(acc))
assert client.get(update_path(theirs)).status_code == 404
assert client.post(rename_path(theirs), {"csrfmiddlewaretoken": token, "name": "X", "expected_version": "1"}).status_code == 404
assert client.post(archive_path(theirs), {"csrfmiddlewaretoken": token, "archived": "1", "expected_version": "1"}).status_code == 404
assert fresh(theirs).name == "Private" and fresh(theirs).archived_at is None
assert client.post(rename_path(acc), {"name": "NoCsrf", "expected_version": "6"}).status_code == 403
assert client.post(archive_path(acc), {"archived": "1", "expected_version": "6"}).status_code == 403
assert client.get(rename_path(acc)).status_code == 405
assert client.get(archive_path(acc)).status_code == 405
''')
