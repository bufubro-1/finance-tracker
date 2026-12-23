"""TASK-011: savings goals, their lifecycle and pages (TC-016, SQLite)."""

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
from finance_tracker.django_app.goals import close_goal, create_goal, goal_list, update_goal
from finance_tracker.django_app.models import Account, Goal, UserSettings, WealthSnapshot
from finance_tracker.django_app.services import (
    UpdateError, create_savings_account, recorded_accounts, set_account_archived, set_reporting_currency,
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
assert "Hedefler" not in page("/")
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
    assert "USD 1,250,000.50" in re.sub(r"<[^>]+>", "", html) and "2027-06-01" in html, path
    assert html.count("<nav") == 1
    assert re.findall(r'<a href="([^"]*)" aria-current="page"', html) == ["/"], path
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
