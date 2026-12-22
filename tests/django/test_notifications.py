"""TASK-043: in-app notifications for recurring occurrences (TC-077, SQLite)."""

SETUP = r'''
import re, secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4
import django
django.setup()
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.exceptions import PermissionDenied
from django.db import OperationalError, connection
from django.test import Client
from django.test.utils import CaptureQueriesContext, setup_test_environment
from django.urls import reverse
from finance_tracker.finance_rules import local_date
from finance_tracker.django_app.identity.models import AdminCredential
from finance_tracker.django_app.models import (
    Account, BalanceObservation, HoldingObservation,
    Notification, RecurringFlow, RecurringOccurrence,
    SavingsMovement, UpdateBatch, UserSettings,
)
from finance_tracker.django_app.services import (
    FAILURE_REASON_LABELS, UpdateError,
    create_recurring_flow, create_savings_account,
    mark_notification_read, mark_notifications_read,
    notification_list, recorded_accounts, resolve_due_occurrences,
    stop_recurring_flow, undo_money_flow, unread_notification_count,
    update_recurring_flow, utc_now,
)
setup_test_environment()
User = get_user_model()
owner = User.objects.create_user("owner@example.invalid", secrets.token_urlsafe(24))
other = User.objects.create_user("other@example.invalid", secrets.token_urlsafe(24))
admin = User.objects.create_user("admin@example.invalid", secrets.token_urlsafe(24), is_staff=True)
BASE_TIME = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)  # Sunday in Istanbul

def at(year, month, day, hour=12, minute=0):
    return lambda: datetime(year, month, day, hour, minute, tzinfo=timezone.utc)

def account(who=owner, name="Ana", amount="1000.00", unit="USD", when=None):
    return create_savings_account(
        who, name=name, unit=unit, opening_balance=amount,
        submission_key=uuid4(), clock=when or (lambda: BASE_TIME),
    ).account

def signed_in(user, *, enforce_csrf=False):
    c = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=enforce_csrf)
    c.force_login(user)
    if user.is_staff and not user.is_superuser:
        key, _ = AdminCredential.objects.get_or_create(
            user=user, credential_id=f"nkey{user.pk:04}",
            defaults={"public_key": b"x", "created_at": utc_now()},
        )
        session = c.session
        session["mfa_credential"] = key.pk
        session["mfa_at"] = utc_now().timestamp()
        session.save()
    return c

def csrf_token(client, path="/bildirimler/"):
    res = client.get(path)
    assert res.status_code == 200, (path, res.status_code)
    html = res.content.decode()
    return re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html)[1], html

def rejects(fn, exc=UpdateError, code=None):
    try:
        fn()
    except exc as error:
        if code is not None:
            assert error.code == code, (error.code, str(error))
        return error
    raise AssertionError("expected rejection")
'''


def test_notification_creation_rollback_undo_and_frozen_snapshot(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc = account(name="Birikim", amount="100.00", unit="USD", when=at(2026, 12, 20))
gold = account(name="Altınım", amount="2.0", unit="gold", when=at(2026, 12, 20))

f_post = create_recurring_flow(
    owner, account_id=acc.pk, name="Haftalık Maaş", direction="add", amount="50.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20),
    submission_key=uuid4(), clock=at(2026, 12, 20),
).flow
f_fail = create_recurring_flow(
    owner, account_id=acc.pk, name="Yüksek Çekim", direction="withdraw", amount="500.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20),
    submission_key=uuid4(), clock=at(2026, 12, 20),
).flow
f_gold = create_recurring_flow(
    owner, account_id=gold.pk, name="Gram Birikim", direction="add", amount="0.5",
    weekday=1, month_day=None, start_date=date(2026, 12, 20),
    submission_key=uuid4(), clock=at(2026, 12, 20),
).flow

# Rollback: if creating Notification raises, neither occurrence, batch nor balance change remains.
before = (
    UpdateBatch.objects.count(),
    BalanceObservation.objects.count(),
    HoldingObservation.objects.count(),
    SavingsMovement.objects.count(),
    RecurringOccurrence.objects.count(),
    Notification.objects.count(),
    Account.objects.get(pk=acc.pk).version,
)
with patch.object(Notification.objects, "create", side_effect=RuntimeError("boom")):
    try:
        resolve_due_occurrences(owner, clock=at(2026, 12, 21, 9, 0))
    except RuntimeError:
        pass
    else:
        raise AssertionError("expected boom")
assert (
    UpdateBatch.objects.count(),
    BalanceObservation.objects.count(),
    HoldingObservation.objects.count(),
    SavingsMovement.objects.count(),
    RecurringOccurrence.objects.count(),
    Notification.objects.count(),
    Account.objects.get(pk=acc.pk).version,
) == before

# Normal resolution: one notification per posted and per failed occurrence.
resolve_due_occurrences(owner, clock=at(2026, 12, 21, 9, 0))
assert Notification.objects.filter(owner=owner).count() == 3
assert unread_notification_count(owner) == 3
assert len(mail.outbox) == 0

# Repeating resolution / load adds none.
resolve_due_occurrences(owner, clock=at(2026, 12, 21, 9, 0))
recorded_accounts(owner, clock=at(2026, 12, 21, 9, 0))
assert Notification.objects.filter(owner=owner).count() == 3

# Inspect items from notification_list.
data = notification_list(owner, clock=at(2026, 12, 21, 9, 0))
items = {item["flow_name"]: item for item in data["notifications"]}
assert set(items) == {"Haftalık Maaş", "Yüksek Çekim", "Gram Birikim"}

posted = items["Haftalık Maaş"]
assert posted["kind"] == "recurring_posted"
assert posted["is_read"] is False
assert posted["account_id"] == acc.pk and posted["account_name"] == "Birikim"
assert posted["direction"] == "add" and posted["direction_label"] == "Para girişi"
assert posted["amount_display"] == "50.00 USD"
assert posted["due_date"] == date(2026, 12, 21)
assert posted["created_at"] == datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
assert posted["created_local"] == "2026-12-21 12:00"
assert posted["result_text"] and posted["failure_reason"] == ""
assert posted["is_undone"] is False

failed = items["Yüksek Çekim"]
assert failed["kind"] == "recurring_failed"
assert failed["direction"] == "withdraw" and failed["direction_label"] == "Para çıkışı"
assert failed["amount_display"] == "500.00 USD"
assert failed["failure_reason"] == FAILURE_REASON_LABELS["excess"]
assert failed["is_undone"] is False

gold_item = items["Gram Birikim"]
assert gold_item["kind"] == "recurring_posted"
assert gold_item["amount_display"] == "0.5 Gram altın"

# Editing the flow afterwards does NOT change the notification's frozen text.
update_recurring_flow(
    owner, flow_id=f_post.pk, expected_version=f_post.version,
    name="Yeni Ad", direction="withdraw", amount="999.00",
    weekday=2, month_day=None, start_date=date(2026, 12, 20),
    clock=at(2026, 12, 21, 10, 0),
)
after_edit = {item["id"]: item for item in notification_list(owner, clock=at(2026, 12, 21, 10, 0))["notifications"]}
assert after_edit[posted["id"]]["flow_name"] == "Haftalık Maaş"
assert after_edit[posted["id"]]["direction"] == "add"
assert after_edit[posted["id"]]["amount_display"] == "50.00 USD"

# Undo adds NO notification, leaves read_at/count unchanged, and marks row as undone.
occ_post = RecurringOccurrence.objects.get(flow=f_post, due_date=date(2026, 12, 21))
mov = SavingsMovement.objects.get(batch=occ_post.posting_batch)
fresh_acc = Account.objects.get(pk=acc.pk)
undo_money_flow(
    owner, movement_id=mov.pk, expected_version=fresh_acc.version,
    submission_key=uuid4(), clock=at(2026, 12, 21, 11, 0),
)
assert Notification.objects.filter(owner=owner).count() == 3
assert unread_notification_count(owner) == 3
after_undo = {item["id"]: item for item in notification_list(owner, clock=at(2026, 12, 21, 11, 0))["notifications"]}
assert after_undo[posted["id"]]["is_undone"] is True
assert after_undo[failed["id"]]["is_undone"] is False
assert len(mail.outbox) == 0

# UTC instant late at night (22:30 UTC) falls on the next local day in Europe/Istanbul (01:30).
resolve_due_occurrences(owner, clock=at(2026, 12, 21, 22, 30))
late_list = notification_list(owner, clock=at(2026, 12, 21, 22, 30))["notifications"]
late_item = late_list[0]
assert late_item["created_at"] == datetime(2026, 12, 21, 22, 30, tzinfo=timezone.utc)
assert late_item["due_date"] == date(2026, 12, 22)
assert late_item["created_local"] == "2026-12-22 01:30"

# Owner with UserSettings.timezone = "America/New_York" sees created_local in that zone (UTC-5 in Dec).
ny_acc = account(other, name="NY", amount="100.00", unit="USD", when=at(2026, 12, 20))
UserSettings.objects.filter(owner=other).update(timezone="America/New_York")
create_recurring_flow(
    other, account_id=ny_acc.pk, name="NY Akış", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20),
    submission_key=uuid4(), clock=at(2026, 12, 20),
)
# 2026-12-22 03:30 UTC is 2026-12-21 22:30 EST (and 2026-12-22 06:30 Istanbul).
resolve_due_occurrences(other, clock=at(2026, 12, 22, 3, 30))
ny_item = notification_list(other, clock=at(2026, 12, 22, 3, 30))["notifications"][0]
assert ny_item["created_at"] == datetime(2026, 12, 22, 3, 30, tzinfo=timezone.utc)
assert ny_item["due_date"] == date(2026, 12, 21)
assert ny_item["created_local"] == "2026-12-21 22:30"
''')


def test_notification_isolation_marking_locking_and_validation(run_django, migrated_prototype):
    run_django(SETUP + r'''
acc1 = account(owner, name="O1", amount="100.00", unit="USD", when=at(2026, 12, 20))
acc2 = account(other, name="O2", amount="100.00", unit="USD", when=at(2026, 12, 20))
create_recurring_flow(
    owner, account_id=acc1.pk, name="Akış1", direction="add", amount="10.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20),
    submission_key=uuid4(), clock=at(2026, 12, 20),
)
create_recurring_flow(
    other, account_id=acc2.pk, name="DiğerAkış", direction="add", amount="20.00",
    weekday=1, month_day=None, start_date=date(2026, 12, 20),
    submission_key=uuid4(), clock=at(2026, 12, 20),
)
resolve_due_occurrences(owner, clock=at(2026, 12, 21, 8, 0))
resolve_due_occurrences(other, clock=at(2026, 12, 21, 8, 0))

# Owner isolation on list and count (unread_notification_count uses exactly one COUNT query).
with CaptureQueriesContext(connection) as q_cnt:
    assert unread_notification_count(owner) == 1
assert len(q_cnt) == 1
assert unread_notification_count(other) == 1
n_owner_1 = Notification.objects.get(owner=owner)
n_other_1 = Notification.objects.get(owner=other)
assert [i["id"] for i in notification_list(owner, clock=at(2026, 12, 21, 8, 0))["notifications"]] == [n_owner_1.pk]
assert [i["id"] for i in notification_list(other, clock=at(2026, 12, 21, 8, 0))["notifications"]] == [n_other_1.pk]

# Foreign, missing, or invalid notification_id -> not_found; invalid inputs do not hit DB or mark pk=1.
assert n_owner_1.pk == 1
for bad_id in (0, -1, "1", True):
    with CaptureQueriesContext(connection) as q_bad:
        rejects(lambda v=bad_id: mark_notification_read(owner, v, clock=at(2026, 12, 21, 9, 0)), code="not_found")
    assert len(q_bad) == 0, (bad_id, [q["sql"] for q in q_bad])
n_owner_1.refresh_from_db()
assert n_owner_1.read_at is None
rejects(lambda: mark_notification_read(owner, n_other_1.pk, clock=at(2026, 12, 21, 9, 0)), code="not_found")
rejects(lambda: mark_notification_read(owner, 999999, clock=at(2026, 12, 21, 9, 0)), code="not_found")
n_other_1.refresh_from_db()
assert n_other_1.read_at is None

# Mark one; second mark keeps original read_at.
t_read1 = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
t_read2 = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
marked = mark_notification_read(owner, n_owner_1.pk, clock=lambda: t_read1)
assert marked.read_at == t_read1
assert unread_notification_count(owner) == 0
marked_again = mark_notification_read(owner, n_owner_1.pk, clock=lambda: t_read2)
assert marked_again.read_at == t_read1
n_owner_1.refresh_from_db()
assert n_owner_1.read_at == t_read1

# Mark all respects up_to_id: a later notification stays unread.
resolve_due_occurrences(owner, clock=at(2026, 12, 28, 8, 0))
n_owner_2 = Notification.objects.filter(owner=owner).order_by("pk").last()
resolve_due_occurrences(owner, clock=at(2027, 1, 4, 8, 0))
n_owner_3 = Notification.objects.filter(owner=owner).order_by("pk").last()
assert n_owner_2.pk < n_owner_3.pk
assert unread_notification_count(owner) == 2

count_marked = mark_notifications_read(owner, up_to_id=n_owner_2.pk, clock=at(2027, 1, 4, 9, 0))
assert count_marked == 1
n_owner_1.refresh_from_db()
n_owner_2.refresh_from_db()
n_owner_3.refresh_from_db()
assert n_owner_1.read_at == t_read1  # untouched
assert n_owner_2.read_at == datetime(2027, 1, 4, 9, 0, tzinfo=timezone.utc)
assert n_owner_3.read_at is None
assert unread_notification_count(owner) == 1
n_other_1.refresh_from_db()
assert n_other_1.read_at is None

# Bad up_to_id -> UpdateError.
for bad in (None, "", "1", 0, -5, True, False):
    rejects(lambda v=bad: mark_notifications_read(owner, up_to_id=v, clock=at(2027, 1, 4, 9, 0)), code="invalid")

# PermissionDenied for admin/staff/anonymous.
for fn in (
    lambda: unread_notification_count(admin),
    lambda: notification_list(admin),
    lambda: mark_notification_read(admin, n_owner_3.pk),
    lambda: mark_notifications_read(admin, up_to_id=n_owner_3.pk),
):
    rejects(fn, exc=PermissionDenied)

# OperationalError("database is locked") -> UpdateError("busy").
with patch("finance_tracker.django_app.models.Notification.objects.filter",
           side_effect=OperationalError("database is locked")):
    rejects(lambda: unread_notification_count(owner), code="busy")
    rejects(lambda: notification_list(owner, clock=at(2027, 1, 4, 9, 0)), code="busy")
    rejects(lambda: mark_notification_read(owner, n_owner_3.pk), code="busy")
    rejects(lambda: mark_notifications_read(owner, up_to_id=n_owner_3.pk), code="busy")
''')


def test_notification_ordering_paging_and_constant_query_count(run_django, migrated_prototype):
    run_django(SETUP + r'''
NOW = utc_now()
TODAY = local_date(NOW, "Europe/Istanbul")
START = TODAY - timedelta(days=400)
t_start = datetime(START.year, START.month, START.day, 12, 0, tzinfo=timezone.utc)
acc = account(name="Sayfa", amount="10000.00", unit="USD", when=lambda: t_start)
create_recurring_flow(
    owner, account_id=acc.pk, name="Haftalık", direction="add", amount="1.00",
    weekday=1, month_day=None, start_date=START,
    submission_key=uuid4(), clock=lambda: t_start,
)
# Find the first Monday strictly after START.
first_mon = START + timedelta(days=(8 - START.isoweekday()) % 7 or 7)

# 1 row: measure service and view query counts (shift schedule_after to TODAY during reads so no new rows resolve).
resolve_due_occurrences(owner, clock=at(first_mon.year, first_mon.month, first_mon.day, 12, 0))
assert Notification.objects.filter(owner=owner).count() == 1
flow = RecurringFlow.objects.get(owner=owner)
orig_after = flow.schedule_after
RecurringFlow.objects.filter(pk=flow.pk).update(schedule_after=TODAY)
client = signed_in(owner)
with CaptureQueriesContext(connection) as q_svc_1:
    notification_list(owner, page=1, clock=lambda: NOW)
with CaptureQueriesContext(connection) as q_web_1:
    assert client.get("/bildirimler/").status_code == 200

# 20 rows: query counts must match 1-row counts exactly.
RecurringFlow.objects.filter(pk=flow.pk).update(schedule_after=orig_after)
for week in range(1, 20):
    day = first_mon + timedelta(days=7 * week)
    resolve_due_occurrences(owner, clock=at(day.year, day.month, day.day, 12, 0))
assert Notification.objects.filter(owner=owner).count() == 20
RecurringFlow.objects.filter(pk=flow.pk).update(schedule_after=TODAY)
with CaptureQueriesContext(connection) as q_svc_20:
    notification_list(owner, page=1, clock=lambda: NOW)
with CaptureQueriesContext(connection) as q_web_20:
    assert client.get("/bildirimler/").status_code == 200
assert len(q_svc_20) == len(q_svc_1), (len(q_svc_1), len(q_svc_20))
assert len(q_web_20) == len(q_web_1), (len(q_web_1), len(q_web_20))

# Reach 50 rows on acc, then add a 51st row with a HIGHER pk and an OLDER created_at (simulating concurrent inserts).
RecurringFlow.objects.filter(pk=flow.pk).update(schedule_after=orig_after)
for week in range(20, 50):
    day = first_mon + timedelta(days=7 * week)
    resolve_due_occurrences(owner, clock=at(day.year, day.month, day.day, 12, 0))
assert Notification.objects.filter(owner=owner).count() == 50
earliest_created = Notification.objects.filter(owner=owner).order_by("created_at").first().created_at
older_mon = first_mon - timedelta(days=7)
t_older_acc = datetime(older_mon.year, older_mon.month, older_mon.day, 12, 0, tzinfo=timezone.utc) - timedelta(days=7)
t_older_resolve = datetime(older_mon.year, older_mon.month, older_mon.day, 12, 0, tzinfo=timezone.utc)
acc_older = account(name="EskiSaat", amount="100.00", unit="USD", when=lambda: t_older_acc)
older_flow = create_recurring_flow(
    owner, account_id=acc_older.pk, name="Eski Akış", direction="add", amount="1.00",
    weekday=1, month_day=None, start_date=older_mon,
    submission_key=uuid4(), clock=lambda: t_older_acc,
).flow
resolve_due_occurrences(owner, clock=lambda: t_older_resolve)
stop_recurring_flow(owner, flow_id=older_flow.pk, expected_version=older_flow.version, clock=lambda: t_older_resolve)
assert Notification.objects.filter(owner=owner).count() == 51
n_high_pk = Notification.objects.filter(owner=owner).order_by("pk").last()
assert n_high_pk.created_at < earliest_created

d50 = first_mon + timedelta(days=7 * 49)
clk = at(d50.year, d50.month, d50.day, 12, 0)

p1 = notification_list(owner, page=1, clock=clk)
p2 = notification_list(owner, page=2, clock=clk)
assert p1["page"] == 1 and p1["num_pages"] == 2 and len(p1["notifications"]) == 50
assert p2["page"] == 2 and p2["num_pages"] == 2 and len(p2["notifications"]) == 1
assert p1["has_previous"] is False and p1["has_next"] is True
assert p2["has_previous"] is True and p2["has_next"] is False

# Strictly newest first by insertion order (-pk), even when higher pk has older created_at.
all_ids = [i["id"] for i in p1["notifications"]] + [i["id"] for i in p2["notifications"]]
expected_ids = list(
    Notification.objects.filter(owner=owner).order_by("-pk").values_list("pk", flat=True)
)
assert all_ids == expected_ids
assert p1["notifications"][0]["id"] == n_high_pk.pk
assert p1["latest_id"] == n_high_pk.pk
assert p2["latest_id"] == p2["notifications"][0]["id"]

# Bad or out-of-range page values clamp to nearest valid page.
assert notification_list(owner, page=0, clock=clk)["page"] == 1
assert notification_list(owner, page=-9, clock=clk)["page"] == 1
assert notification_list(owner, page="abc", clock=clk)["page"] == 1
assert notification_list(owner, page=None, clock=clk)["page"] == 1
assert notification_list(owner, page=True, clock=clk)["page"] == 1
assert notification_list(owner, page=False, clock=clk)["page"] == 1
assert notification_list(owner, page=999, clock=clk)["page"] == 2

# Marking page 1's latest_id leaves nothing unread on page 1 and nothing unread below it (page 2).
assert mark_notifications_read(owner, up_to_id=p1["latest_id"], clock=clk) == 51
assert unread_notification_count(owner) == 0
p1_after = notification_list(owner, page=1, clock=clk)
p2_after = notification_list(owner, page=2, clock=clk)
assert p1_after["has_unread"] is False and all(i["is_read"] for i in p1_after["notifications"])
assert p2_after["has_unread"] is False and all(i["is_read"] for i in p2_after["notifications"])

# One new unread row on page 1 while page 2 is fully read -> page 2 has_unread=False and no mark-all button.
d51 = first_mon + timedelta(days=7 * 50)
clk2 = at(d51.year, d51.month, d51.day, 12, 0)
resolve_due_occurrences(owner, clock=clk2)
assert Notification.objects.filter(owner=owner).count() == 52
assert unread_notification_count(owner) == 1
p1_new = notification_list(owner, page=1, clock=clk2)
p2_read = notification_list(owner, page=2, clock=clk2)
assert p1_new["has_unread"] is True
assert p2_read["has_unread"] is False and len(p2_read["notifications"]) == 2
assert all(i["is_read"] for i in p2_read["notifications"])
RecurringFlow.objects.filter(pk=flow.pk).update(schedule_after=TODAY)
html_p1 = client.get("/bildirimler/").content.decode()
html_p2 = client.get("/bildirimler/?page=2").content.decode()
assert "Tümünü okundu işaretle" in html_p1
assert "Tümünü okundu işaretle" not in html_p2
''')


def test_notifications_web_flow_security_badge_and_escaping(run_django, migrated_prototype):
    run_django(SETUP + r'''
NOW = utc_now()
TODAY = local_date(NOW, "Europe/Istanbul")
anonymous = Client(HTTP_HOST="127.0.0.1")
as_owner = signed_in(owner, enforce_csrf=True)
as_other = signed_in(other, enforce_csrf=True)
as_admin = signed_in(admin)
unverified_staff = Client(HTTP_HOST="127.0.0.1")
unverified_staff.force_login(admin)

# Anonymous redirected; no notification query on anonymous or Admin pages.
res_anon = anonymous.get("/bildirimler/")
assert res_anon.status_code == 302 and res_anon.url == "/login/?next=/bildirimler/"
for c, path in ((anonymous, "/login/"), (as_admin, "/yonetim/"), (as_admin, "/yonetim/saglik/")):
    with CaptureQueriesContext(connection) as queries:
        r = c.get(path)
        assert r.status_code == 200, (path, r.status_code)
    assert not any("django_app_notification" in q["sql"] for q in queries), [q["sql"] for q in queries]

# Admin and unverified staff get 403 on /bildirimler/ and POST endpoints, with zero notification queries.
for c in (as_admin, unverified_staff):
    with CaptureQueriesContext(connection) as staff_queries:
        assert c.get("/bildirimler/").status_code == 403
        assert c.post("/bildirimler/okundu/", {"up_to_id": "1"}).status_code == 403
        assert c.post("/bildirimler/1/okundu/").status_code == 403
    assert not any("django_app_notification" in q["sql"] for q in staff_queries)

# Owner without UserSettings: /bildirimler/, /baslangic/, and 404 do not break; empty state + no badge + no mark-all.
assert not UserSettings.objects.filter(owner=owner).exists()
for path in ("/baslangic/", "/bildirimler/", "/olmayan-sayfa/"):
    r = as_owner.get(path)
    assert r.status_code in (200, 404), (path, r.status_code)
empty_res = as_owner.get("/bildirimler/")
assert "no-store" in empty_res["Cache-Control"]
empty_html = empty_res.content.decode()
assert "Henüz bildirim yok." in empty_html
assert "Tümünü okundu işaretle" not in empty_html
assert 'class="nav-badge"' not in empty_html
assert "okunmamış bildirim" not in empty_html

# Create account + recurring flow with <script> in flow name due TODAY (created 7 days ago), plus a failing flow.
t_past = NOW - timedelta(days=7)
acc = account(owner, name="Ana Hesap", amount="500.00", unit="USD", when=lambda: t_past)
f_xss = create_recurring_flow(
    owner, account_id=acc.pk, name="<script>alert(1)</script>", direction="add", amount="25.00",
    weekday=TODAY.isoweekday(), month_day=None, start_date=TODAY - timedelta(days=7),
    submission_key=uuid4(), clock=lambda: t_past,
).flow
create_recurring_flow(
    owner, account_id=acc.pk, name="Aşırı Çekim", direction="withdraw", amount="9999.00",
    weekday=TODAY.isoweekday(), month_day=None, start_date=TODAY - timedelta(days=7),
    submission_key=uuid4(), clock=lambda: t_past,
)

# Opening /bildirimler/ FIRST after due date resolves both and lists them + shows badge on the SAME request!
res_due = as_owner.get("/bildirimler/")
assert res_due.status_code == 200
html_due = res_due.content.decode()
assert "<script>alert(1)</script>" not in html_due
assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_due
assert "Yeni" in html_due
assert FAILURE_REASON_LABELS["excess"] in html_due
assert "Tümünü okundu işaretle" in html_due
assert f'href="/accounts/{acc.pk}/"' in html_due
assert '<span class="nav-badge" aria-hidden="true">2</span>' in html_due
assert "2 okunmamış bildirim" in html_due
assert len(mail.outbox) == 0

# Undo the posted occurrence -> web page shows "Geri alındı", no new notification added.
occ_xss = RecurringOccurrence.objects.get(flow=f_xss, status="posted")
mov_xss = SavingsMovement.objects.get(batch=occ_xss.posting_batch)
undo_money_flow(
    owner, movement_id=mov_xss.pk, expected_version=Account.objects.get(pk=acc.pk).version,
    submission_key=uuid4(), clock=lambda: NOW,
)
assert "Geri alındı" in as_owner.get("/bildirimler/").content.decode()

# GET never marks anything read.
n_xss = Notification.objects.get(occurrence=occ_xss)
n_fail = Notification.objects.filter(owner=owner).exclude(pk=n_xss.pk).get()
assert n_xss.read_at is None and n_fail.read_at is None
as_owner.get("/bildirimler/")
n_xss.refresh_from_db()
assert n_xss.read_at is None

# Badge also appears on the SAME request when dashboard (/) triggers the resolver!
create_recurring_flow(
    owner, account_id=acc.pk, name="İkinci Akış", direction="add", amount="10.00",
    weekday=TODAY.isoweekday(), month_day=None, start_date=TODAY - timedelta(days=7),
    submission_key=uuid4(), clock=lambda: t_past,
)
dash_html = as_owner.get("/").content.decode()
assert '<span class="nav-badge" aria-hidden="true">3</span>' in dash_html
assert "3 okunmamış bildirim" in dash_html
n1 = n_xss
n2 = Notification.objects.filter(owner=owner).order_by("pk").last()
assert n2.pk > n_fail.pk > n1.pk

# CSRF enforced on both POST endpoints.
assert as_owner.post(f"/bildirimler/{n1.pk}/okundu/").status_code == 403
assert as_owner.post("/bildirimler/okundu/", {"up_to_id": str(n2.pk)}).status_code == 403
assert as_owner.get(f"/bildirimler/{n1.pk}/okundu/").status_code == 405
assert as_owner.get("/bildirimler/okundu/").status_code == 405

# Foreign owner gets 404 on owner's notification id and row stays unread.
other_tok, _ = csrf_token(as_other)
res_foreign = as_other.post(f"/bildirimler/{n1.pk}/okundu/", {"csrfmiddlewaretoken": other_tok})
assert res_foreign.status_code == 404
n1.refresh_from_db()
assert n1.read_at is None

# Mark one via web POST; redirects cleanly to /bildirimler/ (ignores open-redirect attempts).
tok, _ = csrf_token(as_owner)
res_one = as_owner.post(f"/bildirimler/{n1.pk}/okundu/", {
    "csrfmiddlewaretoken": tok, "page": "//evil.example", "next": "https://evil.example",
})
assert res_one.status_code == 302 and res_one.url == "/bildirimler/"
n1.refresh_from_db()
assert n1.read_at is not None
assert unread_notification_count(owner) == 2

# Mark all via web POST with up_to_id = n2.pk, after a later notification n3 arrived -> n3 stays unread!
create_recurring_flow(
    owner, account_id=acc.pk, name="Üçüncü Akış", direction="add", amount="5.00",
    weekday=TODAY.isoweekday(), month_day=None, start_date=TODAY - timedelta(days=7),
    submission_key=uuid4(), clock=lambda: t_past,
)
resolve_due_occurrences(owner, clock=lambda: NOW)
n3 = Notification.objects.filter(owner=owner).order_by("pk").last()
assert n3.pk > n2.pk
res_all = as_owner.post("/bildirimler/okundu/", {
    "csrfmiddlewaretoken": tok, "up_to_id": str(n2.pk), "page": "2",
})
assert res_all.status_code == 302 and res_all.url == "/bildirimler/?page=2"
n2.refresh_from_db()
n_fail.refresh_from_db()
n3.refresh_from_db()
assert n2.read_at is not None and n_fail.read_at is not None and n3.read_at is None
assert unread_notification_count(owner) == 1

# Bad web page parameters and oversized digits never break; page="1" and oversized page redirect to /bildirimler/.
for qs in ("?page=0", "?page=-5", "?page=abc", "?page=999"):
    assert as_owner.get(f"/bildirimler/{qs}").status_code == 200
for clamp_page in ("1", "9" * 30):
    r_all_pg = as_owner.post("/bildirimler/okundu/", {
        "csrfmiddlewaretoken": tok, "up_to_id": str(n2.pk), "page": clamp_page,
    })
    assert r_all_pg.status_code == 302 and r_all_pg.url == "/bildirimler/", (clamp_page, r_all_pg.url)
    r_one_pg = as_owner.post(f"/bildirimler/{n1.pk}/okundu/", {
        "csrfmiddlewaretoken": tok, "page": clamp_page,
    })
    assert r_one_pg.status_code == 302 and r_one_pg.url == "/bildirimler/", (clamp_page, r_one_pg.url)
r_huge = as_owner.post("/bildirimler/okundu/", {
    "csrfmiddlewaretoken": tok, "up_to_id": "9" * 5000, "page": "9" * 5000,
})
assert r_huge.status_code == 302 and r_huge.url == "/bildirimler/"

# Mark remaining read -> badge disappears, mark-all button disappears.
res_all2 = as_owner.post("/bildirimler/okundu/", {
    "csrfmiddlewaretoken": tok, "up_to_id": str(n3.pk),
})
assert res_all2.status_code == 302 and res_all2.url == "/bildirimler/"
after_html = as_owner.get("/bildirimler/").content.decode()
assert 'class="nav-badge"' not in after_html
assert "okunmamış bildirim" not in after_html
assert "Tümünü okundu işaretle" not in after_html

# Badge shows "99+" above 99 while visually hidden text gives exact count.
t_ancient = NOW - timedelta(days=750)
acc_many = account(owner, name="Çoklu", amount="1000.00", unit="USD", when=lambda: t_ancient)
create_recurring_flow(
    owner, account_id=acc_many.pk, name="Çok", direction="add", amount="1.00",
    weekday=3, month_day=None, start_date=TODAY - timedelta(days=750),
    submission_key=uuid4(), clock=lambda: t_ancient,
)
resolve_due_occurrences(owner, clock=lambda: NOW)
cnt = unread_notification_count(owner)
assert cnt > 99
many_html = as_owner.get("/bildirimler/").content.decode()
assert '<span class="nav-badge" aria-hidden="true">99+</span>' in many_html
assert f"{cnt} okunmamış bildirim" in many_html
assert "?page=2" in many_html
assert len(mail.outbox) == 0
''')


def test_notification_busy_degradation_and_context_processor_guards(run_django, migrated_prototype):
    run_django(SETUP + r'''
from types import SimpleNamespace
from finance_tracker.django_app.context_processors import notifications as notifications_context

NOW = utc_now()
TODAY = local_date(NOW, "Europe/Istanbul")
t_past = NOW - timedelta(days=7)
acc = account(owner, name="Kilit", amount="500.00", unit="USD", when=lambda: t_past)
create_recurring_flow(
    owner, account_id=acc.pk, name="Kilit Akışı", direction="add", amount="25.00",
    weekday=TODAY.isoweekday(), month_day=None, start_date=TODAY - timedelta(days=7),
    submission_key=uuid4(), clock=lambda: t_past,
)
resolve_due_occurrences(owner, clock=lambda: NOW)
n = Notification.objects.get(owner=owner)

as_owner = signed_in(owner, enforce_csrf=True)
ok_accounts = as_owner.get("/accounts/")
assert ok_accounts.status_code == 200
assert '<span class="nav-badge" aria-hidden="true">1</span>' in ok_accounts.content.decode()

# Database lock on unread count degrades gracefully: GET /accounts/ stays 200 without badge.
with patch("finance_tracker.django_app.models.Notification.objects.filter",
           side_effect=OperationalError("database is locked")):
    locked_accounts = as_owner.get("/accounts/")
assert locked_accounts.status_code == 200
locked_html = locked_accounts.content.decode()
assert 'class="nav-badge"' not in locked_html
assert "okunmamış bildirim" not in locked_html

# Non-busy errors from unread_notification_count are NOT swallowed.
with patch("finance_tracker.django_app.context_processors.unread_notification_count",
           side_effect=UpdateError("bad", "invalid")):
    ctx_err = notifications_context(SimpleNamespace(user=owner))
    rejects(lambda: bool(ctx_err["unread_notification_count"]), exc=UpdateError, code="invalid")
with patch("finance_tracker.django_app.models.Notification.objects.filter",
           side_effect=OperationalError("disk error")):
    ctx_db = notifications_context(SimpleNamespace(user=owner))
    rejects(lambda: bool(ctx_db["unread_notification_count"]), exc=OperationalError)

# Staff and superuser requests return 0/falsy from context_processors.notifications with zero queries.
superuser = User.objects.create_user("super@example.invalid", secrets.token_urlsafe(24), is_superuser=True)
for non_owner in (admin, superuser):
    with CaptureQueriesContext(connection) as q_staff:
        val = notifications_context(SimpleNamespace(user=non_owner))["unread_notification_count"]
        assert not val and val == 0
    assert len(q_staff) == 0, [q["sql"] for q in q_staff]

# Mark one & mark all redirect with ?busy=1 (combined with page) on database lock and show role="alert".
tok, _ = csrf_token(as_owner)
with patch("finance_tracker.django_app.models.Notification.objects.select_for_update",
           side_effect=OperationalError("database is locked")):
    r_one = as_owner.post(f"/bildirimler/{n.pk}/okundu/", {"csrfmiddlewaretoken": tok})
    assert r_one.status_code == 302 and r_one.url == "/bildirimler/?busy=1"
    r_one_p2 = as_owner.post(f"/bildirimler/{n.pk}/okundu/", {"csrfmiddlewaretoken": tok, "page": "2"})
    assert r_one_p2.status_code == 302 and r_one_p2.url == "/bildirimler/?page=2&busy=1"

with patch("finance_tracker.django_app.models.Notification.objects.filter",
           side_effect=OperationalError("database is locked")):
    r_all = as_owner.post("/bildirimler/okundu/", {"csrfmiddlewaretoken": tok, "up_to_id": str(n.pk)})
    assert r_all.status_code == 302 and r_all.url == "/bildirimler/?busy=1"
    r_all_p2 = as_owner.post("/bildirimler/okundu/", {
        "csrfmiddlewaretoken": tok, "up_to_id": str(n.pk), "page": "2",
    })
    assert r_all_p2.status_code == 302 and r_all_p2.url == "/bildirimler/?page=2&busy=1"

# Invalid up_to_id keeps plain redirect (no ?busy=1).
for bad_id in ("", "abc", "0", "9" * 30):
    r_bad = as_owner.post("/bildirimler/okundu/", {"csrfmiddlewaretoken": tok, "up_to_id": bad_id})
    assert r_bad.status_code == 302 and r_bad.url == "/bildirimler/", (bad_id, r_bad.url)
    r_bad_p2 = as_owner.post("/bildirimler/okundu/", {
        "csrfmiddlewaretoken": tok, "up_to_id": bad_id, "page": "2",
    })
    assert r_bad_p2.status_code == 302 and r_bad_p2.url == "/bildirimler/?page=2", (bad_id, r_bad_p2.url)

# GET /bildirimler/?busy=1 renders role="alert" busy message; arbitrary query value is never echoed.
res_busy = as_owner.get("/bildirimler/?busy=1")
assert res_busy.status_code == 200
busy_html = res_busy.content.decode()
assert 'role="alert"' in busy_html
assert "Bildirim şu anda güncellenemedi. Lütfen tekrar deneyin." in busy_html

res_xss_busy = as_owner.get("/bildirimler/?busy=<script>alert(1)</script>")
assert res_xss_busy.status_code == 200
xss_busy_html = res_xss_busy.content.decode()
assert "<script>alert(1)</script>" not in xss_busy_html
assert 'role="alert"' not in xss_busy_html
assert "Bildirim şu anda güncellenemedi." not in xss_busy_html

res_clean = as_owner.get("/bildirimler/")
assert res_clean.status_code == 200
assert 'role="alert"' not in res_clean.content.decode()
''')
