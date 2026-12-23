"""TASK-011, TASK-029 and TASK-013: savings goals, linked accounts, progress, monthly saving and pages
(TC-012/016/018/019/071, SQLite)."""

SETUP = r'''
import re, secrets
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
import django
django.setup()
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.db import DatabaseError, connection, transaction
from django.test import Client
from django.test.utils import setup_test_environment
from finance_tracker.finance_rules import local_date
from finance_tracker.django_app.goals import (
    close_goal, create_goal, goal_account_options, goal_list, set_goal_accounts, update_goal,
)
from finance_tracker.django_app.models import (
    Account, Asset, Goal, GoalAccountLink, HoldingObservation, UpdateBatch, UserSettings, WealthSnapshot,
)
from finance_tracker.django_app.services import (
    UpdateError, capture_snapshots, create_recurring_flow, create_savings_account, record_money_flow, record_price,
    recorded_accounts, set_account_archived, set_reporting_currency,
)
setup_test_environment()
User = get_user_model()
owner = User.objects.create_user("owner@example.invalid", secrets.token_urlsafe(24))
other = User.objects.create_user("other@example.invalid", secrets.token_urlsafe(24))
def at(year, month, day, hour=12, minute=0):
    return lambda: datetime(year, month, day, hour, minute, tzinfo=timezone.utc)
CLOCK = at(2026, 12, 20)
def account(who=owner, name="Ana", amount="1000.00", unit="USD", when=CLOCK):
    return create_savings_account(
        who, name=name, unit=unit, opening_balance=amount, submission_key=uuid4(), clock=when).account
def goal(who=owner, name="Tatil", target="500.00", target_date=date(2027, 6, 1), key=None):
    return create_goal(who, name=name, target=target, target_date=target_date,
                       submission_key=key or uuid4(), clock=CLOCK)
def edit(item, version=None, who=owner, name="Tatil", target="500.00", target_date=date(2027, 6, 1)):
    return update_goal(who, goal_id=item.pk, expected_version=item.version if version is None else version,
                       name=name, target=target, target_date=target_date)
def rejects(fn, exc=UpdateError, code=None, text=None):
    try:
        fn()
    except exc as error:
        assert code is None or error.code == code, (error.code, str(error))
        assert text is None or text in str(error), str(error)
        return error
    raise AssertionError("expected rejection")
def listed(who=owner, clock=CLOCK):
    return goal_list(who, overview=recorded_accounts(who, clock=clock))
def row(pk):
    return Goal.objects.values().get(pk=pk)
def link(item, *accounts, version=None, who=owner, clock=CLOCK):
    """Link exactly these accounts (or raw ids), by default with the version now saved."""
    return set_goal_accounts(who, goal_id=item.pk, clock=clock,
                             expected_version=row(item.pk)["version"] if version is None else version,
                             account_ids=[getattr(entry, "pk", entry) for entry in accounts])
def links():
    return list(GoalAccountLink.objects.order_by("pk").values())
def linked(item):
    return set(GoalAccountLink.objects.filter(goal=item, released_at=None).values_list("account_id", flat=True))
def progress(item, clock=CLOCK):
    return next(entry for entry in listed(clock=clock)["active"] if entry["id"] == item.pk)["progress"]
def shown(item, *names, clock=CLOCK):
    result = progress(item, clock)
    return tuple(result[name] for name in names)
def flow(acc, direction, amount):
    acc.refresh_from_db()
    record_money_flow(owner, account_id=acc.pk, expected_version=acc.version, direction=direction, amount=amount,
                      submission_key=uuid4(), clock=CLOCK)
def price(acc, amount, day, latest=0):
    asset = HoldingObservation.objects.filter(account=acc).first().asset
    return record_price(owner, asset_id=asset.pk, expected_latest_id=latest, unit_price=amount, effective_date=day,
                        submission_key=uuid4(), clock=CLOCK).price.pk
def archive(acc, archived=True):
    acc.refresh_from_db()
    set_account_archived(owner, account_id=acc.pk, expected_version=acc.version, archived=archived, clock=CLOCK)
'''

WEB = SETUP + r'''
TODAY = local_date(datetime.now(timezone.utc), "Europe/Istanbul")
def signed_in(who, **extra):
    c = Client(HTTP_HOST="127.0.0.1", **extra)
    c.force_login(who)
    return c
client = signed_in(owner)
def page(path, c=client, status=200):
    response = c.get(path)
    assert response.status_code == status, (path, response.status_code)
    assert status != 200 or "no-store" in response["Cache-Control"], path
    return response.content.decode()
def hidden(html, name):
    return re.search(rf'name="{name}" value="([^"]+)"', html)[1]
def posted(path, data, status=200, c=client):
    response = c.post(path, data)
    assert response.status_code == status, (path, response.status_code)
    return response.content.decode() if status == 200 else response
def fields(**changes):
    return {"name": "Tatil", "target": "500.00", "target_date": "2027-06-01"} | changes
'''


def test_create_replays_same_key_and_rejects_changed_payload(run_django, migrated_prototype):
    run_django(SETUP + r'''
account()
key = uuid4()
first = goal(name="  Tatil ", key=key)
assert first.created and (first.goal.name, first.goal.target_minor, first.goal.version) == ("Tatil", 50000, 1)
assert first.goal.owner_id == owner.pk and first.goal.closed_at is None and first.goal.created_at == CLOCK()
again = goal(target="500", key=key)  # the same amount in another spelling is the same intent
assert not again.created and again.goal.pk == first.goal.pk
for change in ({"target": "500.01"}, {"name": "Ev"}, {"target_date": date(2027, 6, 2)}):
    rejects(lambda: goal(key=key, **change), code="key_conflict")
assert Goal.objects.count() == 1
# A key belongs to its owner, and two goals of one owner may share a name.
account(other)
assert goal(other, key=key).created and goal().created
assert Goal.objects.filter(owner=owner, name="Tatil").count() == 2
''')


def test_lost_create_race_replays_the_winner(run_django, migrated_prototype):
    run_django(SETUP + r'''
from unittest.mock import patch
account()
key = uuid4()
winner = goal(key=key)
real, calls = Goal.objects.filter, []
def blind_first(*args, **kwargs):  # the first lookup runs before the winner commits
    calls.append(kwargs)
    return Goal.objects.none() if len(calls) == 1 else real(*args, **kwargs)
def lost(**change):
    calls.clear()
    with patch.object(Goal.objects, "filter", blind_first):
        return goal(key=key, **change)
again = lost()
assert not again.created and again.goal.pk == winner.goal.pk and len(calls) == 2
rejects(lambda: lost(target="1.00"), code="key_conflict")
assert Goal.objects.count() == 1
''')


def test_target_must_be_positive_exact_and_in_range(run_django, migrated_prototype):
    run_django(WEB + r'''
account()
for bad in ("0", "0.00", "-1", "1.001", "10.000,50", "NaN", "Infinity", "1e3", str(2**63), "92233720368547758.08"):
    rejects(lambda: goal(target=bad), code="invalid")
    html = posted("/hedefler/ekle/", fields(target=bad, submission_key=uuid4()))
    assert 'id="id_target_error"' in html and f'value="{bad}"' in html and 'value="Tatil"' in html, bad
for bad in (500.0, True, None):
    rejects(lambda: goal(target=bad), code="invalid")
for bad in ("2027-06-01", None, datetime(2027, 6, 1)):
    rejects(lambda: goal(target_date=bad), code="invalid")
for bad in ("", "x" * 101, "a\u200bb", None):
    rejects(lambda: goal(name=bad), code="invalid", text="hedef adı" if bad != "a\u200bb" else "Hedef adı")
rejects(lambda: goal(key="not-a-key"), code="invalid")
assert not Goal.objects.exists()
assert goal(target="92233720368547758.07").goal.target_minor == 2**63 - 1
assert goal(target="0.01").goal.target_minor == 1
saved = goal().goal
rejects(lambda: edit(saved, target="0"), code="invalid")
for values in ({"target_minor": 0}, {"target_minor": -1}, {"version": 0}):  # the database refuses them too
    try:
        with transaction.atomic():
            Goal.objects.filter(pk=saved.pk).update(**values)
    except DatabaseError:
        continue
    raise AssertionError(values)
''')


def test_goal_needs_an_account_first(run_django, migrated_prototype):
    run_django(WEB + r'''
set_reporting_currency(owner, "EUR")  # settings alone are not enough: the currency can still change
rejects(goal, code="invalid", text="Önce bir hesap oluşturun")
assert client.get("/hedefler/ekle/").url == "/hedefler/"
posted("/hedefler/ekle/", fields(submission_key=uuid4()), 302)
html = page("/hedefler/")
assert "Önce bir hesap oluşturun" in html and "/hedefler/ekle/" not in html
assert not Goal.objects.exists()
assert ">Hedefler</h2>" not in page("/")  # no goal card; the navigation and the door stay
# An archived account still locks the currency, so its owner may have goals and sees them.
acc = account(unit="EUR")
set_account_archived(owner, account_id=acc.pk, expected_version=acc.version, archived=True, clock=CLOCK)
assert goal(name="Arşivli").created
assert "Arşivli" in page("/hedefler/") and "Arşivli" in page("/")
''')


def test_overdue_follows_the_owners_local_day(run_django, migrated_prototype):
    run_django(SETUP + r'''
account()
past = goal(name="Geçmiş", target_date=date(2020, 1, 1)).goal
today = goal(name="Bugün", target_date=date(2026, 12, 20)).goal
goal(name="Uzak", target_date=date.max); goal(name="Eski", target_date=date.min)
def overdue(clock):
    return {item["name"]: item["overdue"] for item in listed(clock=clock)["active"]}
expected = {"Geçmiş": True, "Bugün": False, "Uzak": False, "Eski": True}
assert recorded_accounts(owner, clock=CLOCK)["today"] == date(2026, 12, 20)
assert overdue(CLOCK) == expected
# 23:59 in Istanbul is still the deadline; one minute later the day is over although UTC says the 20th.
assert overdue(at(2026, 12, 20, 20, 59)) == expected
assert overdue(at(2026, 12, 20, 21, 0)) == expected | {"Bugün": True}
assert [item["name"] for item in listed()["active"]] == ["Eski", "Geçmiş", "Bugün", "Uzak"]
# A closed goal is not late any more.
close_goal(owner, goal_id=past.pk, expected_version=1, clock=CLOCK)
assert [(item["name"], item["overdue"]) for item in listed()["closed"]] == [("Geçmiş", False)]
''')


def test_past_deadline_is_saved_and_labelled_overdue(run_django, migrated_prototype):
    run_django(WEB + r'''
account()
posted("/hedefler/ekle/", fields(target_date=(TODAY - timedelta(days=1)).isoformat(), submission_key=uuid4()), 302)
item = Goal.objects.get()
paths = ("/", "/hedefler/", f"/hedefler/{item.pk}/")
assert all("Süresi geçti" in page(path) for path in paths)
''')


def test_deadline_today_is_not_overdue(run_django, migrated_prototype):
    run_django(WEB + r'''
account()
item = goal(target_date=TODAY).goal
for path in ("/", "/hedefler/", f"/hedefler/{item.pk}/"):
    html = page(path)
    assert "Tatil" in html and ("Süresi geçti" in html) <= (local_date(datetime.now(timezone.utc), "Europe/Istanbul") > TODAY)
''')


def test_stale_edit_changes_nothing(run_django, migrated_prototype):
    run_django(WEB + r'''
account()
item = goal().goal
saved = edit(item, name="Ev", target="750.25", target_date=date(2028, 1, 1))
assert (saved.name, saved.target_minor, saved.target_date, saved.version) == ("Ev", 75025, date(2028, 1, 1), 2)
before = row(item.pk)
assert before["submission_key"] == item.submission_key and before["fingerprint"] == item.fingerprint
rejects(lambda: edit(item, version=1, name="Araba"), code="stale")
# Repeating the edit, with the old or the new version, is a replay and adds no version.
for version in (1, 2):
    assert edit(item, version=version, name="Ev", target="750.25", target_date=date(2028, 1, 1)).version == 2
for version in (0, True, "1", None):
    rejects(lambda: update_goal(owner, goal_id=item.pk, expected_version=version, name="X", target="1",
                                target_date=date(2028, 1, 1)), code="invalid")
rejects(lambda: close_goal(owner, goal_id=item.pk, expected_version=1, clock=CLOCK), code="stale")
assert row(item.pk) == before
path = f"/hedefler/{item.pk}/"
html = posted(path, fields(name="Araba", expected_version=1))
assert "Hedef başka bir güncellemeyle değişti" in html and 'value="Araba"' in html
assert f'href="{path}">Formu güncel bilgilerle yeniden aç' in html
html = posted(path + "kapat/", {"expected_version": 1})
assert "Hedef başka bir güncellemeyle değişti" in html and "<details" in html and " open>" in html
assert row(item.pk) == before
''')


def test_closed_goal_cannot_be_edited_or_reopened(run_django, migrated_prototype):
    run_django(WEB + r'''
account()
item = edit(goal().goal, name="Ev")
closed = close_goal(owner, goal_id=item.pk, expected_version=2, clock=CLOCK)
assert closed.closed_at == CLOCK() and closed.version == 3
before = row(item.pk)
# Closing again is a replay for any version and keeps the first time; an edit is refused.
for version in (1, 2, 3):
    assert close_goal(owner, goal_id=item.pk, expected_version=version, clock=at(2026, 12, 21)).closed_at == CLOCK()
for version in (2, 3):
    rejects(lambda: edit(item, version=version, name="Ev"), code="invalid", text="Kapatılmış hedef düzenlenemez")
path = f"/hedefler/{item.pk}/"
html = page(path)
assert "Kapatıldı" in html and "<form method=\"post\" action=\"/hedefler/" not in html
assert "Kapatılmış hedef düzenlenemez" in posted(path, fields(name="Yeni", expected_version=3))
# A tab from before the edit: closing is already done, and even an invalid edit says why nothing was saved.
assert posted(path + "kapat/", {"expected_version": 1}, 302).url == "/hedefler/?closed=1"
html = posted(path, fields(target="0", expected_version=1))
assert 'role="alert"' in html and "Kapatılmış hedef düzenlenemez" in html
assert row(item.pk) == before
assert listed()["active"] == [] and [entry["id"] for entry in listed()["closed"]] == [item.pk]
assert "Kapatılan hedefler" in page("/hedefler/")
html = page("/")
assert path not in html and "Etkin hedef yok" in html and 'href="/hedefler/"' in html
''')


def test_close_leaves_balances_unchanged(run_django, migrated_prototype):
    run_django(SETUP + r'''
account(); account(name="Altın", unit="gold", amount="2.5")
def state():
    overview = recorded_accounts(owner, clock=CLOCK)
    return overview, list(Account.objects.order_by("pk").values()), WealthSnapshot.objects.count()
before = state()
item = goal().goal
assert state() == before
close_goal(owner, goal_id=item.pk, expected_version=1, clock=CLOCK)
assert state() == before
''')


def test_other_owner_gets_404_and_admin_is_refused(run_django, migrated_prototype):
    run_django(WEB + r'''
account(); account(other)
item = goal(name="Gizli hedef").goal
before = row(item.pk)
foreign = signed_in(other)
detail, close = f"/hedefler/{item.pk}/", f"/hedefler/{item.pk}/kapat/"
page(detail, foreign, 404)
posted(detail, fields(expected_version=1), 404, foreign)
posted(close, {"expected_version": 1}, 404, foreign)
assert "Gizli hedef" not in page("/hedefler/", foreign) + page("/", foreign)
rejects(lambda: edit(item, who=other), code="not_found")
rejects(lambda: close_goal(other, goal_id=item.pk, expected_version=1), code="not_found")
staff = User.objects.create_user("staff@example.invalid", secrets.token_urlsafe(24), is_staff=True)
admin = signed_in(staff)
for path in ("/hedefler/", "/hedefler/ekle/", detail):
    page(path, admin, 403)
for path in ("/hedefler/ekle/", detail, close):
    posted(path, {}, 403, admin)
for call in (lambda: goal(staff), lambda: edit(item, who=staff), lambda: goal_list(staff, overview={}),
             lambda: close_goal(staff, goal_id=item.pk, expected_version=1)):
    rejects(call, exc=PermissionDenied)
assert client.post("/hedefler/").status_code == client.get(close).status_code == 405
strict = signed_in(owner, enforce_csrf_checks=True)
for path in ("/hedefler/ekle/", detail, close):
    posted(path, fields(expected_version=1, submission_key=uuid4()), 403, strict)
anonymous = Client(HTTP_HOST="127.0.0.1")
for path in ("/hedefler/", "/hedefler/ekle/", detail):
    assert anonymous.get(path).url.startswith("/login/")
assert row(item.pk) == before and Goal.objects.count() == 1
''')


def test_pages_create_edit_and_close_a_goal(run_django, migrated_prototype):
    run_django(WEB + r'''
account()
assert "Etkin hedef yok" in page("/hedefler/")
html = page("/")
assert "Etkin hedef yok" in html and 'href="/hedefler/"' in html
html = page("/hedefler/ekle/")
data = fields(name="<b>Ev</b>", target="1250000.50", submission_key=hidden(html, "submission_key"))
for _ in range(2):  # a double click
    assert posted("/hedefler/ekle/", data, 302).url == "/hedefler/?created=1"
item = Goal.objects.get()
assert "Hedef oluşturuldu." in page("/hedefler/?created=1")
detail = f"/hedefler/{item.pk}/"
for path in ("/", "/hedefler/", detail):
    html = page(path)
    assert "&lt;b&gt;Ev&lt;/b&gt;" in html and "<b>Ev</b>" not in html
    assert "USD 1,250,000.50" in re.sub(r"<[^>]+>", "", html), path
    assert "2027-06-01" in html or path == "/"  # the compact card leaves the date to the goal pages
    assert html.count("<nav") == 1
    assert re.findall(r'<a href="([^"]*)" aria-current="page"', html) == ["/" if path == "/" else "/hedefler/"], path
assert detail in page("/") and detail in page("/hedefler/")
html = page(detail)
assert 'name="target" value="1250000.50"' in html and 'name="target_date" value="2027-06-01"' in html
data = fields(name="Yazlık", expected_version=hidden(html, "expected_version"))
for _ in range(2):
    assert posted(detail, data, 302).url == detail + "?saved=1"
assert "Değişiklikler kaydedildi." in page(detail + "?saved=1")
item.refresh_from_db()
assert (item.name, item.target_minor, item.version) == ("Yazlık", 50000, 2)
assert "alan zorunlu" in posted(detail, fields(name="", expected_version=2)).lower()
assert "Hedef bilgileri geçersiz." in posted(detail + "kapat/", {})
for _ in range(2):
    assert posted(detail + "kapat/", {"expected_version": 2}, 302).url == "/hedefler/?closed=1"
assert "Hedef kapatıldı." in page("/hedefler/?closed=1")
''')


def test_migration_0013_reverses_and_reapplies(run_django, migrated_prototype):
    run_django(SETUP + r'''
account(); goal()
def tables():
    return set(connection.introspection.table_names())
call_command("migrate", "django_app", "0012", interactive=False, verbosity=0)
assert "django_app_goal" not in tables() and Account.objects.count() == 1
call_command("migrate", interactive=False, verbosity=0)
assert "django_app_goal" in tables() and Goal.objects.count() == 0
assert goal().created
''')


def test_withdrawal_lowers_progress_and_is_never_blocked(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(); item = goal(target="2000.00").goal
assert progress(item) == {"linked": False}
link(item, acc)
facts = ("percent", "tenths", "known", "remaining", "excess", "incomplete", "stale")
assert shown(item, *facts) == ("%50.0", 500, "1,000.00", "1,000.00", None, False, False)
flow(acc, "withdraw", "1000.00")  # the whole balance: a goal locks nothing
assert shown(item, *facts) == ("%0.0", 0, "0.00", "2,000.00", None, False, False)  # a known zero
flow(acc, "add", "1999.99")
assert shown(item, *facts) == ("%99.9", 999, "1,999.99", "0.01", None, False, False)
flow(acc, "add", "0.01")
assert shown(item, *facts) == ("%100.0", 1000, "2,000.00", "0.00", None, False, False)
flow(acc, "add", "500.00")
assert shown(item, *facts) == ("%100.0", 1000, "2,500.00", "0.00", "500.00", False, False)
''')


def test_missing_price_is_incomplete_not_zero(run_django, migrated_prototype):
    run_django(SETUP + r'''
cash, euro = account(), account(name="Euro", unit="EUR", amount="10")
bare = Account.objects.create(owner=owner, name="Boş", normalized_name="boş", unit="USD", created_at=CLOCK())
item = goal(target="2000.00").goal
link(item, cash, euro)
assert shown(item, "percent", "known", "incomplete") == ("%50.0", "1,000.00", True)
# Nothing known at all is unknown, not zero. An account without any balance record is as unknown as a missing price.
for only in ((euro,), (bare,), (euro, bare)):
    link(item, *only)
    assert shown(item, "linked", "percent", "overflow") == (True, None, False), only
price(euro, "50", date(2026, 12, 20))
link(item, euro)
assert shown(item, "percent", "known", "incomplete") == ("%25.0", "500.00", False)
''')


def test_stale_price_marks_progress(run_django, migrated_prototype):
    run_django(SETUP + r'''
cash, euro = account(), account(name="Euro", unit="EUR", amount="10")
latest = price(euro, "50", date(2026, 12, 1))
item, without = goal(target="2000.00").goal, goal(name="Nakit").goal
link(item, euro); link(without, cash)
assert shown(item, "stale", "percent") == (True, "%25.0") and shown(without, "stale") == (False,)
archive(euro)
assert shown(item, "stale") == (False,)  # not counted, so its price qualifies nothing
archive(euro, False)
price(euro, "100", date(2026, 12, 20), latest)
assert shown(item, "stale", "percent") == (False, "%50.0")
''')


def test_unknown_extra_holding_of_an_old_account_counts_as_unknown(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(); item = goal(target="2000.00").goal
link(item, acc)
coin = Asset.objects.create(owner=owner, kind="gold", currency="", unit="ceyrek", karat=22)
batch = UpdateBatch.objects.create(owner=owner, submission_key=uuid4(), fingerprint="c" * 64, recorded_at=CLOCK())
HoldingObservation.objects.create(owner=owner, account=acc, asset=coin, batch=batch, quantity=1,
                                  effective_date=date(2026, 12, 20), recorded_at=CLOCK())
assert shown(item, "percent", "known", "incomplete") == ("%50.0", "1,000.00", True)
overview = recorded_accounts(owner, clock=CLOCK)
option, = goal_account_options(goal_list(owner, overview=overview), item.pk, overview)
assert option["value"] == "1,000.00" and option["incomplete"]
''')


def test_links_change_no_total_share_or_snapshot(run_django, migrated_prototype):
    run_django(SETUP + r'''
cash, euro, late = account(), account(name="Euro", unit="EUR", amount="10"), account(name="Ek", amount="5")
price(euro, "20", date(2026, 12, 20))
item = goal().goal
def state():
    capture_snapshots(owner, clock=CLOCK)
    return (recorded_accounts(owner, clock=CLOCK),
            list(Account.objects.order_by("pk").values()), list(WealthSnapshot.objects.order_by("pk").values()))
before = state()
assert before[0]["total_balance"] == "1,205.00" and len(before[2]) == 1  # 1000 + 10 x 20 + 5 (TC-012)
link(item, cash, euro); assert state() == before
link(item, late); assert state() == before
close_goal(owner, goal_id=item.pk, expected_version=3, clock=CLOCK); assert state() == before
''')


def test_linking_keeps_an_open_money_form_valid(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(); item = goal().goal
def add(version):
    record_money_flow(owner, account_id=acc.pk, expected_version=version, direction="add", amount="1.00",
                      submission_key=uuid4(), clock=CLOCK)
link(item, acc); add(acc.version)  # the version from before the link
link(item); add(acc.version + 1)
assert Account.objects.get().version == acc.version + 2
''')


def test_archived_account_stops_counting_and_returns(run_django, migrated_prototype):
    run_django(SETUP + r'''
main, other_one = account(), account(name="Kumbara", amount="500.00")
item = goal(target="2000.00").goal
link(item, main, other_one)
assert shown(item, "percent", "archived") == ("%75.0", [])
before = links()
archive(other_one)
assert shown(item, "percent", "known", "incomplete", "archived") == ("%50.0", "1,000.00", False, ["Kumbara"])
archive(main)  # all archived: nothing counts, which is a known zero
assert shown(item, "percent", "known", "incomplete", "archived") == ("%0.0", "0.00", False, ["Ana", "Kumbara"])
archive(main, False); archive(other_one, False)
assert shown(item, "percent", "archived") == ("%75.0", []) and links() == before
# An archived account keeps its link while the set changes, can leave, and cannot come back or join anew.
archive(other_one)
link(item, other_one); assert linked(item) == {other_one.pk}
link(item, other_one, main); assert linked(item) == {other_one.pk, main.pk}
link(item, main); assert linked(item) == {main.pk}
before = links(), row(item.pk)
rejects(lambda: link(item, main, other_one), code="invalid", text="Arşiv")
rejects(lambda: link(item, other_one), code="invalid", text="Arşiv")
assert (links(), row(item.pk)) == before
''')


def test_close_releases_links_and_account_can_join_another_goal(run_django, migrated_prototype):
    run_django(SETUP + r'''
main, stored, free = account(), account(name="Arşivli", amount="5"), account(name="Serbest", amount="7")
item, second = goal().goal, goal(name="Ev").goal
link(item, main, stored, free); archive(stored); link(item, main, stored)
early = [entry for entry in links() if entry["released_at"]]
before = list(Account.objects.order_by("pk").values())
later = at(2026, 12, 21)
closed = close_goal(owner, goal_id=item.pk, expected_version=3, clock=later)
assert linked(item) == set() and closed.closed_at == later() and closed.version == 4
assert {entry["account_id"]: entry["released_at"] for entry in links()} == {
    main.pk: later(), stored.pk: later(), free.pk: CLOCK()} and early[0] in links()
assert list(Account.objects.order_by("pk").values()) == before
entry, = listed()["closed"]
assert entry["progress"] is None and entry["accounts"] == []
link(second, main); assert linked(second) == {main.pk}
rejects(lambda: link(item, main), code="invalid", text="Kapatılmış")
rejects(lambda: link(item), code="invalid", text="Kapatılmış")  # also for the empty set it already has
''')


def test_second_goal_cannot_take_a_linked_account(run_django, migrated_prototype):
    run_django(SETUP + r'''
main, free = account(), account(name="Serbest")
first, second = goal(name="Tatil").goal, goal(name="Ev").goal
link(first, main)
before = links(), row(second.pk)
rejects(lambda: link(second, free, main), code="linked", text="Tatil")
assert (links(), row(second.pk)) == before
try:  # the database refuses a second active link too
    with transaction.atomic():
        GoalAccountLink.objects.create(owner=owner, goal=second, account=main, created_at=CLOCK())
except DatabaseError:
    pass
else:
    raise AssertionError("two active links")
link(first); link(second, free, main)
assert linked(first) == set() and linked(second) == {free.pk, main.pk}
''')


def test_lost_link_race_is_the_same_normal_error(run_django, migrated_prototype):
    run_django(SETUP + r'''
from unittest.mock import patch
from finance_tracker.django_app import goals
main = account(); first, second = goal(name="Tatil").goal, goal(name="Ev").goal
link(first, main)
before, real, calls = (links(), row(second.pk)), goals._refuse_taken, []
def blind_first(*args):  # the check runs before the winner commits
    calls.append(args)
    return None if len(calls) == 1 else real(*args)
with patch.object(goals, "_refuse_taken", blind_first):
    rejects(lambda: link(second, main), code="linked", text="Tatil")
assert len(calls) == 2 and (links(), row(second.pk)) == before
''')


def test_foreign_account_id_is_rejected(run_django, migrated_prototype):
    run_django(SETUP + r'''
main, theirs = account(), account(other)
item = goal().goal
link(item, main)
before = links(), row(item.pk)
errors = {str(rejects(lambda: link(item, main, bad), code="not_found")) for bad in (theirs, 999999, 0, -1, 2**70)}
assert len(errors) == 1
for bad in (True, "1", None, 1.0):
    rejects(lambda: link(item, bad), code="invalid")
rejects(lambda: link(item, main, who=other, version=1), code="not_found", text="Hedef")
assert (links(), row(item.pk)) == before
''')


def test_the_requested_set_replaces_the_links_once(run_django, migrated_prototype):
    run_django(SETUP + r'''
a, b, c = account(name="A"), account(name="B"), account(name="C")
item = goal().goal
assert link(item, a, b).version == 2 and linked(item) == {a.pk, b.pk}
before = links()
# The set that is already linked is a replay for any version, in any order and with repeats.
for version in (1, 2, 9):
    assert link(item, b, a, a, version=version).version == 2
assert links() == before
rejects(lambda: link(item, c, version=1), code="stale"); rejects(lambda: link(item, version=1), code="stale")
for version in (0, True, "2", None):
    rejects(lambda: set_goal_accounts(owner, goal_id=item.pk, expected_version=version, account_ids=[]), code="invalid")
assert links() == before
later = at(2026, 12, 21)
assert link(item, b, c, clock=later).version == 3 and linked(item) == {b.pk, c.pk}
now = links()
assert now[0] == before[0] | {"released_at": later()} and now[1] == before[1]  # the kept link is untouched
assert now[2]["created_at"] == later() and now[2]["account_id"] == c.pk and now[2]["owner_id"] == owner.pk
assert link(item).version == 4 and linked(item) == set() and link(item).version == 4
link(item, a); assert linked(item) == {a.pk} and len(links()) == 4  # a new row, the old one stays released
''')


def test_a_link_the_overview_has_not_seen_is_unknown(run_django, migrated_prototype):
    run_django(SETUP + r'''
from django.test.utils import CaptureQueriesContext
main = account(); item, second = goal(target="2000.00").goal, goal(name="Ev").goal
link(item, main)
overview = recorded_accounts(owner, clock=CLOCK)  # read before the next account exists
new = account(name="Yeni")
link(item, main, new)
def entry():
    return next(entry for entry in goal_list(owner, overview=overview)["active"] if entry["id"] == item.pk)
assert entry()["progress"]["percent"] == "%50.0" and entry()["progress"]["incomplete"]
# The form must offer it as linked: an option that is left out would be released by the next save.
options = goal_account_options(goal_list(owner, overview=overview), item.pk, overview)
assert [(option["name"], option["linked"]) for option in options] == [("Ana", True), ("Yeni", True)]
link(item, new); link(second, main)
assert entry()["progress"]["percent"] is None
options = goal_account_options(goal_list(owner, overview=overview), item.pk, overview)
assert [(option["name"], option["linked"], option["other_goal"]) for option in options] == [("Ana", False, "Ev"), ("Yeni", True, None)]
with CaptureQueriesContext(connection) as queries:
    goal_list(owner, overview=overview)
assert len(queries) == 2, [query["sql"] for query in queries]  # goals and links, however many there are
''')


def test_progress_above_the_supported_limit_is_unknown(run_django, migrated_prototype):
    run_django(WEB + r'''
limit = "92233720368547758.07"
big, more = account(name="Bir", amount=limit), account(name="İki", amount="0.01")
item = goal(target=limit).goal
link(item, big); assert shown(item, "percent", "overflow") == ("%100.0", False)
link(item, big, more); assert shown(item, "percent", "overflow") == (None, True)
for path in ("/", "/hedefler/", f"/hedefler/{item.pk}/"):
    html = page(path)
    assert "desteklenen sınırı aşıyor" in html and "<progress" not in html, path
# An old price is named although there is no percent it could qualify.
euro = account(name="Euro", unit="EUR", amount="10"); price(euro, "20", date(2026, 12, 1))
link(item, big, euro); assert shown(item, "percent", "overflow", "stale") == (None, True, True)
for path in ("/hedefler/", f"/hedefler/{item.pk}/"):
    section = re.search(r'<div class="goal-progress">.*?</div>', page(path), re.S)[0]
    assert section.count('<span class="badge-stale">Eski fiyat</span>') == 1 and "hesaplandı" not in section, path
''')


def test_progress_is_the_same_on_every_page_with_its_text(run_django, migrated_prototype):
    run_django(WEB + r'''
cash, euro, stored = account(), account(name="Euro", unit="EUR", amount="10"), account(name="Eski kumbara")
item = goal(name="<b>Ev</b>", target="3000.50").goal
detail = f"/hedefler/{item.pk}/"
def texts():
    for path in ("/hedefler/", detail):
        html = page(path)
        section = re.search(r'<div class="goal-progress">.*?</div>', html, re.S)[0]
        yield section, " ".join(re.sub(r"<[^>]+>", "", section).split())
def facts():
    """The rows of the goal's card on Hedefler."""
    return re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", re.search(r'<dl class="goal-facts">.*?</dl>', page("/hedefler/"), re.S)[0])
TARGET = ("Hedef", "USD 3,000.50")
assert facts() == [TARGET]
for section, text in texts():
    assert "Hesap bağlayın" in text and "<progress" not in section and f'href="{detail}#hesaplar"' in section
link(item, euro)
for section, text in texts():
    assert "değeri bilinmiyor" in text and "<progress" not in section and "0.00" not in text and "%" not in text
assert facts() == [TARGET, ("Hesaplar", "Euro")]
link(item, cash, euro, stored); archive(stored)
assert facts() == [("Biriken", "USD 1,000.00"), TARGET, ("Hesaplar", "Ana, Eski kumbara, Euro")]
for section, text in texts():
    bar = re.search(r"<progress[^>]*>", section)[0]
    assert 'max="1000"' in bar and 'value="333"' in bar and 'aria-label="&lt;b&gt;Ev&lt;/b&gt; ilerlemesi"' in bar
    for fact in ("%33.3", "USD 1,000.00", "USD 2,000.50", "Bilinen değerlerle", "Eski kumbara"):
        assert fact in text, (fact, text)
    assert "sayılmıyor" in text and "Eski fiyat" not in text and "Hedefin üzerinde" not in text
price(euro, "250", date(2026, 12, 1))
for section, text in texts():
    assert "%100.0" in text and "Hedefin üzerinde: USD 499.50" in text and "Eski fiyat" in text
    assert "Bilinen değerlerle" not in text
close_goal(owner, goal_id=item.pk, expected_version=3)
assert facts() == [TARGET]
for path in ("/hedefler/", detail):
    html = page(path)
    assert "goal-progress" not in html and "Hesap bağlayın" not in html and 'name="accounts"' not in html
''')


def test_goal_page_links_accounts(run_django, migrated_prototype):
    run_django(WEB + r'''
cash, euro = account(name="<i>Nakit</i>"), account(name="Euro", unit="EUR", amount="10")
taken, stored, hidden_one = account(name="Bağlı"), account(name="Depo"), account(name="Raf")
price(euro, "20", date(2026, 12, 1))
item, second = goal().goal, goal(name="Yazlık").goal
link(second, taken); link(item, stored); archive(stored); archive(hidden_one)
detail = f"/hedefler/{item.pk}/"; path = detail + "hesaplar/"
def options(html):
    found = {}
    for label in re.findall(r"<label.*?</label>", re.search(r'<fieldset.*?</fieldset>', html, re.S)[0], re.S):
        box = re.search(r"<input[^>]*>", label)[0]
        found[int(re.search(r'value="(\d+)"', box)[1])] = (
            " checked" in box, " disabled" in box, " ".join(re.sub(r"<[^>]+>", "", label).split()))
    return found
html = page(detail)
assert 'id="hesaplar"' in html and "<legend" in html and "<i>Nakit" not in html
shown_options = options(html)
assert set(shown_options) == {cash.pk, euro.pk, taken.pk, stored.pk}  # an archived account that is not linked is no option
assert shown_options[cash.pk][:2] == (False, False) and "USD 1,000.00" in shown_options[cash.pk][2]
assert "USD 200.00" in shown_options[euro.pk][2] and "Eski fiyat" in shown_options[euro.pk][2]
assert shown_options[taken.pk][:2] == (False, True) and "Yazlık" in shown_options[taken.pk][2]
assert shown_options[stored.pk][:2] == (True, False) and "Arşivde, sayılmıyor" in shown_options[stored.pk][2]
data = {"expected_version": 2, "accounts": [cash.pk, stored.pk]}
for _ in range(2):  # a double click
    assert posted(path, data, 302).url == detail + "?saved=1"
assert linked(item) == {cash.pk, stored.pk} and row(item.pk)["version"] == 3
assert options(page(detail))[cash.pk][0]
before = links(), row(item.pk)
def refused(data, text):
    html = posted(path, data)
    assert 'role="alert"' in html and text in html, text
    assert (links(), row(item.pk)) == before
    return html
# Old ticks stay together with their old version, so sending them again cannot undo the other change.
html = refused({"expected_version": 2, "accounts": [euro.pk]}, "Hedef başka bir güncellemeyle değişti")
section = re.search(r'<section[^>]*id="hesaplar".*?</section>', html, re.S)[0]
assert {pk for pk, option in options(html).items() if option[0]} == {euro.pk} and hidden(section, "expected_version") == "2"
assert f'href="{detail}">Formu güncel bilgilerle yeniden aç' in section
theirs = account(other)
for bad in (theirs.pk, 999999, 2**70, "x", ""):
    refused({"expected_version": 3, "accounts": [cash.pk, bad]}, "Bağlanacak hesap bulunamadı.")
html = refused({"expected_version": 3, "accounts": [cash.pk, taken.pk]}, "Yazlık")
assert options(html)[taken.pk][:2] == (False, True) and options(html)[cash.pk][0]
refused({"expected_version": 3, "accounts": [hidden_one.pk]}, "Arşiv")
refused({"accounts": [cash.pk]}, "Hedef bilgileri geçersiz.")
assert posted(path, {"expected_version": 3}, 302) and linked(item) == set()
close_goal(owner, goal_id=item.pk, expected_version=4)
before = links(), row(item.pk)
refused({"expected_version": 5, "accounts": [cash.pk]}, "Kapatılmış hedef düzenlenemez")
''')


def test_link_route_is_private_and_post_only(run_django, migrated_prototype):
    run_django(WEB + r'''
main = account(); account(other)
item = goal().goal
path, data = f"/hedefler/{item.pk}/hesaplar/", {"expected_version": 1, "accounts": [main.pk]}
assert client.get(path).status_code == 405
posted(path, data, 404, signed_in(other))
posted(path, data, 403, signed_in(owner, enforce_csrf_checks=True))
staff = User.objects.create_user("staff@example.invalid", secrets.token_urlsafe(24), is_staff=True)
posted(path, data, 403, signed_in(staff))
rejects(lambda: link(item, main, who=staff), exc=PermissionDenied)
assert Client(HTTP_HOST="127.0.0.1").post(path, data).url.startswith("/login/")
assert links() == [] and row(item.pk)["version"] == 1
''')


def test_opening_a_goal_page_posts_due_flows_and_saves_the_day(run_django, migrated_prototype):
    run_django(WEB + r'''
NOON = datetime.now(timezone.utc)
def visit(name, path):
    who = User.objects.create_user(f"{name}@example.invalid", secrets.token_urlsafe(24))
    opened = lambda: NOON - timedelta(days=4)
    acc = account(who, when=opened)
    due = TODAY - timedelta(days=1)
    create_recurring_flow(who, account_id=acc.pk, name="Haftalık", direction="add", amount="250.00",
                          weekday=due.isoweekday(), month_day=None, start_date=due, submission_key=uuid4(), clock=opened)
    item = goal(who, target="5000.00").goal
    link(item, acc, who=who)
    html = page(path.format(item.pk), signed_in(who))
    assert "%25.0" in html and "USD 1,250.00" in html, path
    # recorded_accounts() posts flows as well; only prepare_read() also saves the day's point of wealth (FR-015).
    points = list(WealthSnapshot.objects.filter(owner=who).values_list("subtotal_minor", flat=True))
    assert points and points[-1] == 125000, (path, points)
visit("list", "/hedefler/")
visit("detail", "/hedefler/{}/")
''')


SAVING = r'''
def saving(item, clock=CLOCK):
    return shown(item, "status", "monthly", "months", clock=clock)
def overdue(item, clock=CLOCK):
    return next(entry for entry in listed(clock=clock)["active"] if entry["id"] == item.pk)["overdue"]
'''


def test_monthly_saving_rounds_up_over_the_months_left(run_django, migrated_prototype):
    run_django(SETUP + SAVING + r'''
acc = account(); item = goal(target="1001.00", target_date=date(2027, 2, 1)).goal
assert progress(item) == {"linked": False}  # nothing linked, so nothing to suggest
link(item, acc)
assert saving(item) == ("plan", "0.34", 3) and shown(item, "remaining") == ("1.00",)  # 1.00 over three months
item = edit(item, version=2, target="1001.00", target_date=date(2026, 12, 20))
assert saving(item) == ("plan", "1.00", 1) and not overdue(item)  # a deadline today still leaves this month
archive(acc)  # all archived is a known zero, so the suggestion covers the whole target
assert saving(item) == ("plan", "1,001.00", 1) and shown(item, "archived") == (["Ana"],)
''')


def test_monthly_saving_follows_the_owners_local_day(run_django, migrated_prototype):
    run_django(SETUP + SAVING + r'''
acc = account(); item = goal(target="1001.00", target_date=date(2027, 1, 1)).goal
link(item, acc)
# 21:30 UTC on 31 December is already 1 January in Istanbul: one month fewer.
assert saving(item, at(2026, 12, 31, 20, 59)) == ("plan", "0.50", 2)
assert saving(item, at(2026, 12, 31, 21, 30)) == ("plan", "1.00", 1)
assert saving(item, at(2027, 1, 1, 20, 59)) == ("plan", "1.00", 1) and not overdue(item, at(2027, 1, 1, 20, 59))
assert saving(item, at(2027, 1, 1, 21, 30)) == ("overdue", None, None) and overdue(item, at(2027, 1, 1, 21, 30))
''')


def test_a_funded_goal_is_never_overdue(run_django, migrated_prototype):
    run_django(SETUP + SAVING + r'''
acc = account(); item = goal(target="1000.00", target_date=date(2026, 12, 19)).goal
assert overdue(item)  # nothing linked: the late date is all that is known
link(item, acc)
assert saving(item)[0] == "funded" and not overdue(item)
flow(acc, "withdraw", "0.01")
assert saving(item) == ("overdue", None, None) and overdue(item) and shown(item, "remaining") == ("0.01",)
item = edit(item, version=2, target="999.99", target_date=date(2027, 6, 1))
assert saving(item)[0] == "funded" and not overdue(item)
''')


def test_no_monthly_saving_without_a_known_value_or_an_open_goal(run_django, migrated_prototype):
    run_django(SETUP + SAVING + r'''
limit = "92233720368547758.07"
euro, big, more = account(name="Euro", unit="EUR", amount="10"), account(name="Bir", amount=limit), account(name="İki")
item = goal(target=limit, target_date=date(2020, 1, 1)).goal
link(item, euro); assert shown(item, "percent", "status") == (None, None) and overdue(item)
link(item, big, more); assert shown(item, "overflow", "status") == (True, None)
close_goal(owner, goal_id=item.pk, expected_version=3, clock=CLOCK)
entry, = listed()["closed"]
assert entry["progress"] is None and not entry["overdue"]
''')


def test_pages_show_the_monthly_saving_and_what_qualifies_it(run_django, migrated_prototype):
    run_django(WEB + r'''
from unittest.mock import patch
cash, euro, gold = account(), account(name="Euro", unit="EUR", amount="10"), account(name="Altın", unit="gold", amount="1")
item = goal(target="1001.00", target_date=date(2027, 2, 1)).goal
PLAN, NOTE = "Aylık önerilen birikim: USD 0.34 · 3 ay", "Yalnızca göstergedir; gelirinizi ve yatırım getirisini hesaba katmaz."
FUNDED, LATE, LEFT = "Hedefe ulaşıldı", "Süresi geçti", "Kalan: USD"
MISSING, OLD = "Eksik değerlerle hesaplandı", "Eski fiyatlarla hesaplandı"
def check(yes, no):
    for path in ("/hedefler/", f"/hedefler/{item.pk}/"):
        with patch("finance_tracker.django_app.views.utc_now", CLOCK):
            html = page(path)
        text = " ".join(re.sub(r"<[^>]+>", "", html.split("<main", 1)[1]).split())
        for fact in yes:
            assert text.count(fact) == 1, (path, fact, text)
        for fact in no:
            assert fact not in text, (path, fact, text)
def change(target, day):
    edit(item, version=row(item.pk)["version"], target=target, target_date=day)
SUGGESTION = "Aylık önerilen birikim"
check(["Hesap bağlayın"], [SUGGESTION, NOTE, FUNDED, LATE, MISSING, OLD])
link(item, cash); check([PLAN, NOTE, LEFT + " 1.00"], [FUNDED, LATE, MISSING, OLD])
link(item, cash, euro); check([PLAN, NOTE, MISSING], [OLD])
latest = price(euro, "0.01", date(2026, 12, 1))
change("1001.10", date(2027, 2, 1)); check([PLAN, NOTE, OLD], [MISSING])
link(item, cash, euro, gold); check([PLAN, NOTE, OLD, MISSING], [FUNDED])
change("1001.10", date(2026, 12, 19))
check(["Süresi geçti · kalan USD 1.00", "USD 1.00", OLD, MISSING], [SUGGESTION, NOTE, FUNDED, LEFT])
change("1000.00", date(2026, 12, 19))
check([FUNDED, OLD, MISSING], [SUGGESTION, NOTE, LATE, LEFT])
link(item, cash); check([FUNDED], [SUGGESTION, NOTE, LATE, LEFT, OLD, MISSING])
link(item, euro); check([LATE + " · kalan USD 999.90", OLD], [MISSING, LEFT])
close_goal(owner, goal_id=item.pk, expected_version=row(item.pk)["version"], clock=CLOCK)
for path in ("/hedefler/", f"/hedefler/{item.pk}/"):
    html = page(path)
    assert not any(fact in html for fact in (SUGGESTION, NOTE, FUNDED, LATE))
''')


def test_a_refused_form_leads_to_its_message_and_a_saved_one_to_the_top(run_django, migrated_prototype):
    run_django(WEB + r'''
account(); item = goal().goal
detail = f"/hedefler/{item.pk}/"
def section(html, action):
    """The section with this form, and the fragment its action leads to."""
    found, = [part for part in re.findall(r"<section.*?</section>", html, re.S) if f'action="{action}#' in part]
    return found, re.search(rf'action="{action}#([^"]+)"', found)[1]
for action, done in ((detail + "hesaplar/", detail + "?saved=1"), (detail, detail + "?saved=1"),
                     (detail + "kapat/", "/hedefler/?closed=1")):
    refused, target = section(posted(action, {}), action)
    assert re.search(rf'id="{target}"[^>]*role="alert"', refused), action
    # The browser keeps the fragment over the redirect. The saved page has no such id, so it opens at its message on top.
    html = page(done)
    assert 'role="status"' in html and f'id="{target}"' not in html and f'id="{target}"' not in page(detail), action
html = page(detail + "?saved=1")  # above the progress block, which fills a small first screen
assert html.index("Değişiklikler kaydedildi.") < html.index('class="goal-progress"')
''')


HUB = WEB + r'''
from html import unescape
from unittest.mock import patch
def hub(who=client):
    # The link of the heading, then (link, text, value of the bar) of every row, then all text of the goal card.
    with patch("finance_tracker.django_app.views.utc_now", CLOCK):
        html = page("/", who)
    card = re.search(r'<section class="[^"]*" aria-labelledby="goal-card-heading">.*?</section>', html, re.S)[0]
    text = lambda part: " ".join(unescape(re.sub(r"<[^>]+>", " ", part)).split())
    rows = [(re.search(r'href="([^"]*)"', row)[1], text(row), re.findall(r'<progress max="1000" value="(\d+)"', row))
            for row in re.findall(r"<li>(.*?)</li>", card, re.S)]
    return text(re.search(r'<header>.*?(<a href="/hedefler/".*?</a>)', card, re.S)[1]), rows, text(card)
'''


def test_compact_goals_keep_every_state(run_django, migrated_prototype):
    run_django(HUB + r'''
limit = "92233720368547758.07"
cash, euro = account(), account(name="Euro", unit="EUR", amount="10")
item = goal(name="<b>Ev</b>", target="1001.00", target_date=date(2027, 2, 1)).goal
detail = f"/hedefler/{item.pk}/"
INDICATIVE = "Yalnızca göstergedir; gelirinizi ve yatırım getirisini hesaba katmaz."
def only():
    _, ((href, text, bar),), whole = hub()
    assert href == detail and text.startswith("<b>Ev</b> "), (href, text)
    assert whole.count(INDICATIVE) == ("Aylık öneri" in text), whole  # said once, and only beside a suggestion
    return text.removeprefix("<b>Ev</b> "), bar
def change(target, day):
    edit(item, version=row(item.pk)["version"], target=target, target_date=day, name="<b>Ev</b>")
assert only() == ("Hesap bağlayın Hedef USD 1,001.00", [])
link(item, euro); assert only() == ("Bilinmiyor Bağlı hesapların değeri bilinmiyor Hedef USD 1,001.00", [])
link(item, cash); assert only() == ("%99.9 Aylık öneri USD 0.34 · 3 ay Hedef USD 1,001.00", ["999"])
link(item, cash, euro)
assert only() == ("%99.9 Aylık öneri USD 0.34 · 3 ay · Bilinen değerlerle Hedef USD 1,001.00", ["999"])
price(euro, "0.01", date(2026, 12, 1)); change("1001.10", date(2027, 2, 1))
assert only() == ("Eski fiyat %99.9 Aylık öneri USD 0.34 · 3 ay Hedef USD 1,001.10", ["999"])
change("1001.10", date(2026, 12, 19))
assert only() == ("Süresi geçti Eski fiyat %99.9 Kalan USD 1.00 Hedef USD 1,001.10", ["999"])
change("1000.00", date(2026, 12, 19)); link(item, cash)
assert only() == ("%100.0 Hedefe ulaşıldı Hedef USD 1,000.00", ["1000"])
link(item); assert only() == ("Süresi geçti Hesap bağlayın Hedef USD 1,000.00", [])  # late although nothing is linked
change(limit, date(2027, 2, 1)); link(item, account(name="Bir", amount=limit), account(name="İki", amount="0.01"))
assert only() == (f"Bilinmiyor Bağlı hesapların toplamı desteklenen sınırı aşıyor Hedef USD 92,233,720,368,547,758.07", [])
# An archived account is not counted, and the row says so in every state.
NOTE = "Arşivdeki hesap sayılmıyor"
old, gold = account(name="Eski", amount="700"), account(name="Altın", unit="gold", amount="1")
change("1001.00", date(2027, 2, 1)); link(item, old, cash); archive(old)
assert only() == (f"%99.9 Aylık öneri USD 0.34 · 3 ay · {NOTE} Hedef USD 1,001.00", ["999"])
link(item, old, cash, gold)
assert only() == (f"%99.9 Aylık öneri USD 0.34 · 3 ay · Bilinen değerlerle · {NOTE} Hedef USD 1,001.00", ["999"])
link(item, old, gold); assert only() == (f"Bilinmiyor Bağlı hesapların değeri bilinmiyor · {NOTE} Hedef USD 1,001.00", [])
link(item, old); assert only() == (f"%0.0 Aylık öneri USD 333.67 · 3 ay · {NOTE} Hedef USD 1,001.00", ["0"])
change("1001.00", date(2026, 12, 19))
assert only() == (f"Süresi geçti %0.0 Kalan USD 1,001.00 · {NOTE} Hedef USD 1,001.00", ["0"])
''')


def test_hub_shows_the_four_nearest_goals(run_django, migrated_prototype):
    run_django(HUB + r'''
cash = account(); account(other)
goal(other, name="YABANCI")
head, rows, text = hub()
assert rows == [] and "Etkin hedef yok" in text and head == "Hedefler"
made = {day: goal(name=f"Hedef {day}", target_date=date(2027, 1, day)).goal for day in (4, 2, 3, 1)}
head, rows, text = hub()
assert [row[0] for row in rows] == [f"/hedefler/{made[day].pk}/" for day in (1, 2, 3, 4)] and head == "Hedefler"
link(goal(name="Son", target="2000.00", target_date=date(2028, 1, 1)).goal, cash)  # its suggestion is not on this page
head, rows, text = hub()
assert "göstergedir" not in text
assert len(rows) == 4 and head == "Tümü (5) hedef" and "Son" not in text and "YABANCI" not in text
''')
