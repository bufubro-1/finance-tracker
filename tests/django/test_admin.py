"""TASK-026: TC-057 access matrix and TC-073 sanitized health with synthetic identities only."""


ADMIN_SETUP = r'''
import io
import secrets
import socket
from unittest.mock import patch
def reject(*args, **kwargs):
    raise AssertionError("Unexpected external call")
socket.socket.connect = reject
import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.test.utils import setup_test_environment
from django.urls import URLPattern, get_resolver, reverse
setup_test_environment()
from finance_tracker.django_app.identity import services
from finance_tracker.django_app.identity.models import AdminCredential, Invitation
from finance_tracker.django_app.models import Account
from finance_tracker.django_app.services import create_savings_account, utc_now
User = get_user_model()
password = secrets.token_urlsafe(24)
admin = User.objects.create_user("admin@example.invalid", password, is_staff=True)
member = User.objects.create_user("member@example.invalid", password, email_verified=True)
def signed_in(user):
    client = Client(HTTP_HOST="127.0.0.1")
    client.force_login(user)
    if user.is_staff and not user.is_superuser:
        verify_key(client, user)
    return client
def verify_key(client, user):
    # What a successful assertion leaves behind; test_mfa.py covers the ceremony itself.
    key, _ = AdminCredential.objects.get_or_create(
        user=user, credential_id=f"key{user.pk:04}", defaults={"public_key": b"x", "created_at": utc_now()})
    session = client.session
    session["mfa_credential"] = key.pk
    session["mfa_at"] = utc_now().timestamp()
    session.save()
anonymous = Client(HTTP_HOST="127.0.0.1")
as_admin, as_member = signed_in(admin), signed_in(member)

PUBLIC = {"login", "logout", "accept_invitation", "password_reset", "password_reset_done",
          "password_reset_confirm", "password_reset_complete", "mfa_verify", "mfa_enroll"}
FINANCIAL = {
    "dashboard", "onboarding", "accounts", "create_account", "account_detail",
    "undo_money_flow", "rename_account", "archive_account",
    "create_recurring_flow", "edit_recurring_flow", "stop_recurring_flow",
    "notifications", "mark_notifications_read", "mark_notification_read",
    "prices", "record_price", "refresh_prices", "history", "confirm_interval",
    "goals", "create_goal", "goal_detail", "close_goal", "set_goal_accounts",
    "profile", "export_data", "reports", "create_report", "report_detail",
    "save_report_schedule",
}
ADMIN = {"admin_members", "admin_suspend", "admin_reactivate", "admin_invitations",
         "admin_revoke", "admin_health", "admin_keys", "admin_step_up", "admin_remove_key"}
def path_for(name):
    kwargs = {"token": "x", "uidb64": "MQ", "pk": member.pk, "flow_pk": 1, "asset_pk": 1}
    pattern = next(p for p in get_resolver().url_patterns if p.name == name)
    return reverse(name, kwargs={key: kwargs[key] for key in pattern.pattern.converters})
'''


def test_every_route_denies_by_default(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
patterns = get_resolver().url_patterns
# A nested include or unnamed route must be classified here before it can ship.
assert all(isinstance(p, URLPattern) and p.name for p in patterns), patterns
names = {p.name for p in patterns}
assert names == PUBLIC | FINANCIAL | ADMIN, names ^ (PUBLIC | FINANCIAL | ADMIN)
assert {p.name for p in patterns if str(p.pattern).startswith("yonetim/")} == ADMIN
for name in names - PUBLIC:
    responses = [anonymous.get(path_for(name)), anonymous.post(path_for(name))]
    for response in responses:
        assert response.status_code == 405 or (
            response.status_code == 302 and response.url.startswith("/login/")), (name, response.status_code)
    assert any(r.status_code == 302 for r in responses), name
superuser = User.objects.create_user("super@example.invalid", password, is_staff=True, is_superuser=True)
for name in ADMIN:
    for client in (as_member, signed_in(superuser)):
        assert client.get(path_for(name)).status_code == 403, name
        assert client.post(path_for(name)).status_code == 403, name
for name in FINANCIAL:
    if name in {"rename_account", "archive_account", "undo_money_flow", "stop_recurring_flow",
                "mark_notifications_read", "mark_notification_read", "record_price", "refresh_prices",
                "confirm_interval", "close_goal", "set_goal_accounts", "create_report", "save_report_schedule"}:
        assert as_admin.get(path_for(name)).status_code == 405, name
        assert as_admin.post(path_for(name), {}).status_code == 403, name
    else:
        assert as_admin.get(path_for(name)).status_code == 403, name
assert as_admin.post(path_for("create_account"), {}).status_code == 403
assert as_admin.post(path_for("account_detail"), {}).status_code == 403
assert as_admin.post(path_for("create_recurring_flow"), {}).status_code == 403
assert as_admin.post(path_for("edit_recurring_flow"), {}).status_code == 403
assert as_admin.post(path_for("create_goal"), {}).status_code == 403
assert as_admin.post(path_for("goal_detail"), {}).status_code == 403
assert as_admin.post(path_for("profile"), {}).status_code == 403
member.refresh_from_db()
assert member.is_active and not Invitation.objects.exists() and not Account.objects.exists()
for call in (lambda: services.revoke_invitation("n@example.invalid", actor=member),
             lambda: services.suspend_user(admin.email, actor=member),
             lambda: services.reactivate_user(admin.email, actor=member)):
    try:
        call()
    except PermissionDenied:
        pass
    else:
        raise AssertionError("Service accepted a non-Admin actor")
assert "django.contrib.admin" not in settings.INSTALLED_APPS
assert as_admin.get("/admin/").status_code == 404
''')


def test_admin_administers_membership_with_sanitized_pages(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
create_savings_account(member, name="Sentinel Kumbara", unit="USD",
                       opening_balance="987654.32", submission_key="00000000-0000-4000-8000-000000000001")
pages = []
def page(response, status=200):
    assert response.status_code == status and "no-store" in response["Cache-Control"], response.status_code
    pages.append(response.content.decode())
    return pages[-1]

html = page(as_admin.get("/yonetim/"))
assert "member@example.invalid" in html and "admin@example.invalid" in html
assert "Yönetici" in html and "Kullanıcı" in html and 'href="/accounts/"' not in html
assert f"/yonetim/uyeler/{member.pk}/askiya-al/" in html
assert f"/yonetim/uyeler/{admin.pk}/askiya-al/" not in html  # No self-suspend button.

response = as_admin.post("/yonetim/davetler/", {"email": "new@example.invalid"})
assert response.status_code == 405 and not Invitation.objects.exists()
token = services.issue_invitation("revoke@example.invalid")
pending = Invitation.objects.get(email="revoke@example.invalid")
assert "revoke@example.invalid" in page(as_admin.get("/yonetim/davetler/"))
assert as_admin.get(f"/yonetim/davetler/{pending.pk}/iptal/").status_code == 405
assert as_admin.post(f"/yonetim/davetler/{pending.pk}/iptal/").status_code == 302
pending.refresh_from_db()
assert pending.revoked_at
assert "revoke@example.invalid" not in page(as_admin.get("/yonetim/davetler/"))
token = services.issue_invitation("revoke@example.invalid")
assert as_admin.post(f"/yonetim/davetler/{pending.pk}/iptal/").status_code == 404  # Stale page.
assert services.pending_invitations().filter(email="revoke@example.invalid").count() == 1

before = User.objects.get(pk=member.pk)
suspend = f"/yonetim/uyeler/{member.pk}/askiya-al/"
assert as_admin.get(suspend).status_code == 405
csrf_client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
csrf_client.force_login(admin)
verify_key(csrf_client, admin)
assert csrf_client.post(suspend).status_code == 403
member.refresh_from_db()
assert member.is_active and Session.objects.filter(pk=as_member.session.session_key).exists()
forged = {"email": "stolen@example.invalid", "is_staff": "1", "is_superuser": "1",
          "password": "forged", "new_password1": "forged"}
member_session = as_member.session.session_key
assert as_admin.post(suspend, forged).status_code == 302
member.refresh_from_db()
assert not member.is_active and not Session.objects.filter(pk=member_session).exists()
for field in ("email", "password", "is_staff", "is_superuser"):
    assert getattr(member, field) == getattr(before, field), field
assert as_admin.post(f"/yonetim/uyeler/{member.pk}/etkinlestir/", forged).status_code == 302
member.refresh_from_db()
assert member.is_active and member.email == before.email and not member.is_staff
assert as_admin.post("/yonetim/uyeler/999999/askiya-al/").status_code == 404
assert "askıya alamazsınız" in page(as_admin.post(f"/yonetim/uyeler/{admin.pk}/askiya-al/"), 400)

html = page(as_admin.get("/yonetim/saglik/"))
assert "Erişilebilir" in html and "Bekleyen geçiş yok" in html and "yapılandırılmadı" in html
import re
def jobs(html):
    return re.findall(r'<tr><th scope="row">([^<]*rapor[^<]*)</th><td>(\d+)</td></tr>', html)
assert jobs(html) == [("Etkin rapor zamanlamaları", "0"), ("Duraklatılan rapor zamanlamaları", "0"), ("Oluşturulamayan otomatik raporlar", "0")]
assert "Zamanlanmış işler" not in html
from datetime import date, time
from finance_tracker.django_app.models import JobOccurrence, ReportSchedule
now = pending.created_at
for n, (active, state) in enumerate((
    (True, {"enabled": True}), (True, {"enabled": True}), (False, {"enabled": True}),  # a suspended User gets no report
    (True, {"enabled": False}), (True, {"enabled": True, "paused_at": now}),
)):
    ReportSchedule.objects.create(owner=User.objects.create_user(f"plan{n}@example.invalid", password, is_active=active),
                                  month_day=1, at=time(9), active_from=now, **state)
JobOccurrence.objects.create(owner=member, kind="report", period_start=date(2026, 11, 1), due_at=now, status="failed", resolved_at=now)
def reminders(html):
    return re.findall(r'<tr><th scope="row">([^<]*hatırlatma[^<]*)</th><td>(\d+)</td></tr>', html)
FAILED, UNCLEAR = "Gönderilemeyen hatırlatma e-postaları", "Sonucu belirsiz hatırlatma e-postaları"
assert reminders(html) == [(FAILED, "0"), (UNCLEAR, "0")]
# One that may be tried again counts too: once the report is due it never is, and would be in no count.
for n, (state, attempts) in enumerate((("sent", 1), ("sending", 1), ("failed", 1), ("failed", 3), ("uncertain", 1)), start=1):
    JobOccurrence.objects.create(owner=member, kind="reminder", period_start=date(2026, n, 1), due_at=now, status=state, attempts=attempts,
                                 claimed_at=now, resolved_at=None if state == "sending" else now)
html = page(as_admin.get("/yonetim/saglik/"))
assert reminders(html) == [(FAILED, "2"), (UNCLEAR, "1")]
assert jobs(html) == [("Etkin rapor zamanlamaları", "2"), ("Duraklatılan rapor zamanlamaları", "1"), ("Oluşturulamayan otomatik raporlar", "1")]
JobOccurrence.objects.all().delete(); ReportSchedule.objects.all().delete(); User.objects.filter(email__startswith="plan").delete()
User.objects.create_user("asleep@example.invalid", password, is_active=False)
User.objects.create_user("asleep-admin@example.invalid", password, is_active=False, is_staff=True)
counts = services.health()
assert (counts["active_members"], counts["suspended_members"], counts["active_admins"]) == (1, 1, 1), counts
html = page(as_admin.get("/yonetim/davetler/"))
assert "revoke@example.invalid" in html and 'name="email"' not in html
for html in pages:
    assert token not in html and "/invite/" not in html and Invitation.objects.last().token_hash not in html
    for private in ("Sentinel Kumbara", "987,654.32", "987654.32", "98765432"):
        assert private not in html, private
from django.db import DatabaseError
with patch("finance_tracker.django_app.identity.services.MigrationExecutor",
           side_effect=DatabaseError("PRIVATE-SENTINEL")):
    html = page(as_admin.get("/yonetim/saglik/"))
assert "Erişilemiyor" in html and "PRIVATE-SENTINEL" not in html
''')


def test_health_with_a_pending_migration_still_says_so(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
from django.core.management import call_command
call_command("migrate", "django_app", "0016", interactive=False, verbosity=0)
response = as_admin.get("/yonetim/saglik/"); html = response.content.decode()
assert response.status_code == 200 and "Bekleyen geçiş var" in html and "Erişilebilir" in html and "rapor" not in html
''')


def test_forged_owner_and_role_fields_on_financial_form_are_ignored(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
response = as_member.post("/accounts/create/", {
    "name": "Sentetik", "unit": "USD", "opening_balance": "1.00",
    "submission_key": "00000000-0000-4000-8000-000000000002",
    "owner": admin.pk, "is_staff": "1", "is_superuser": "1", "email": "x@example.invalid"})
assert response.status_code == 302
assert Account.objects.get().owner == member
member.refresh_from_db()
assert member.email == "member@example.invalid" and not member.is_staff and not member.is_superuser
''')


def test_self_and_last_admin_suspension_are_refused_and_sessions_end(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
def refused(call, kind):
    try:
        call()
    except kind:
        pass
    else:
        raise AssertionError("Suspension accepted")
refused(lambda: services.suspend_user(admin.email, actor=admin), services.SelfSuspensionError)
refused(lambda: services.suspend_user(admin.email), services.LastAdminError)
try:
    call_command("suspend_user", admin.email, stdout=io.StringIO())
except CommandError as error:
    assert "last active Admin" in str(error)
admin.refresh_from_db()
assert admin.is_active and Session.objects.filter(pk=as_admin.session.session_key).exists()

# Written through the ORM: create_admin allows one Admin, this exercises the defense in depth.
second = User.objects.create_user("second@example.invalid", password, is_staff=True)
as_second = signed_in(second)
second_session = as_second.session.session_key
assert as_admin.post(f"/yonetim/uyeler/{second.pk}/askiya-al/").status_code == 302
second.refresh_from_db()
assert not second.is_active and not Session.objects.filter(pk=second_session).exists()
# A suspended Admin's stale object cannot act, and the survivor is again the last one.
refused(lambda: services.suspend_user(member.email, actor=second), PermissionDenied)
refused(lambda: services.suspend_user(admin.email), services.LastAdminError)
services.suspend_user(second.email)  # Already inactive: not a last-Admin change.
assert as_second.get("/yonetim/").status_code == 302
''')


def test_login_sends_each_role_to_its_own_surface(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
AdminCredential.objects.create(user=admin, credential_id="keylogin", public_key=b"x", created_at=utc_now())
for user, target in ((admin, "/login/anahtar/"), (member, "/baslangic/")):
    response = Client(HTTP_HOST="127.0.0.1").post("/login/", {"username": user.email, "password": password})
    assert response.status_code == 302 and response.url == target, (user.email, response.url)
''')


def test_create_admin_command_never_promotes_or_echoes(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
admin.delete()  # Bootstrap starts with no Admin at all.
def create(address, *entries):
    output = io.StringIO()
    with patch("getpass.getpass", side_effect=entries):
        call_command("create_admin", address, stdout=output, stderr=output)
    return output.getvalue()
def refused(address, *entries):
    count = User.objects.count()
    try:
        create(address, *entries)
    except CommandError as error:
        assert password not in str(error)
    else:
        raise AssertionError("Admin created")
    assert User.objects.count() == count
refused(member.email, password, password)
refused("MEMBER@example.invalid", password, password)
refused("not-an-address", password, password)
refused("ops@example.invalid", password, password + "x")
refused("ops@example.invalid", "1234", "1234")
refused("ops@example.invalid", EOFError())
member.refresh_from_db()
assert not member.is_staff
assert password not in create(" Ops@Example.INVALID ", password, password)
ops = User.objects.get(email="ops@example.invalid")
assert ops.is_staff and ops.is_active and not ops.email_verified and not ops.is_superuser
assert ops.check_password(password)

# Only one Admin, whatever its state; the refusal is fixed text.
for change in ({}, {"is_active": False}, {"is_staff": False, "is_superuser": True}):
    User.objects.filter(pk=ops.pk).update(**change)
    count = User.objects.count()
    for address in ("second@example.invalid", ops.email):
        try:
            create(address, password, password)
        except CommandError as error:
            assert str(error) == "An Admin already exists; only one Admin is allowed. Nothing changed.", error
        else:
            raise AssertionError("Second Admin created")
    assert User.objects.count() == count
''')


def test_web_cannot_reactivate_an_admin(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
for flags in ({"is_staff": True}, {"is_superuser": True}):
    target = User.objects.create_user(f"{next(iter(flags))}@example.invalid", password, is_active=False, **flags)
    path = f"/yonetim/uyeler/{target.pk}/etkinlestir/"
    assert path not in as_admin.get("/yonetim/").content.decode()
    assert as_admin.post(path).status_code == 403
    try:
        services.reactivate_user(target.email, actor=admin)
    except PermissionDenied:
        pass
    else:
        raise AssertionError("Admin reactivated")
    target.refresh_from_db()
    assert not target.is_active
''')


def test_admin_nav_requires_a_verified_admin(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
superuser = User.objects.create_user("super@example.invalid", password, is_staff=True, is_superuser=True)
def nav(client):
    return 'href="/yonetim/' in client.get("/").content.decode()  # 403 or dashboard, both use base.html.
assert nav(as_admin)
assert not nav(signed_in(superuser)) and not nav(as_member)
''')
