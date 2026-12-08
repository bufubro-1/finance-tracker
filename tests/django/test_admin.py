"""TASK-026: TC-057 access matrix and TC-073 sanitized health with synthetic identities only."""

from pathlib import Path

import pytest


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
from django.test import Client, override_settings
from django.test.utils import setup_test_environment
from django.urls import URLPattern, get_resolver, reverse
setup_test_environment()
from finance_tracker.django_app.identity import services
from finance_tracker.django_app.identity.models import Invitation
from finance_tracker.django_app.models import Account
from finance_tracker.django_app.services import create_savings_account
User = get_user_model()
password = secrets.token_urlsafe(24)
admin = User.objects.create_user("admin@example.invalid", password, is_staff=True)
member = User.objects.create_user("member@example.invalid", password, email_verified=True)
def signed_in(user):
    client = Client(HTTP_HOST="127.0.0.1")
    client.force_login(user)
    return client
anonymous = Client(HTTP_HOST="127.0.0.1")
as_admin, as_member = signed_in(admin), signed_in(member)

PUBLIC = {"login", "logout", "accept_invitation", "password_reset", "password_reset_done",
          "password_reset_confirm", "password_reset_complete"}
FINANCIAL = {"dashboard", "accounts", "create_account"}
ADMIN = {"admin_members", "admin_suspend", "admin_reactivate", "admin_invitations",
         "admin_revoke", "admin_health"}
def path_for(name):
    kwargs = {"token": "x", "uidb64": "MQ", "pk": member.pk}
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
    assert as_admin.get(path_for(name)).status_code == 403, name
assert as_admin.post(path_for("create_account"), {}).status_code == 403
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
create_savings_account(member, name="Sentinel Kumbara", currency="USD",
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


def test_forged_owner_and_role_fields_on_financial_form_are_ignored(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
response = as_member.post("/accounts/create/", {
    "name": "Sentetik", "currency": "USD", "opening_balance": "1.00",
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
for user, target in ((admin, "/yonetim/"), (member, "/")):
    response = Client(HTTP_HOST="127.0.0.1").post("/login/", {"username": user.email, "password": password})
    assert response.status_code == 302 and response.url == target, (user.email, response.url)
''')


def test_admin_routes_are_closed_without_the_development_flag(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
assert settings.ADMIN_SURFACE_ENABLED
with override_settings(ADMIN_SURFACE_ENABLED=False):
    for name in ADMIN:
        for client in (anonymous, as_member, as_admin):
            assert client.get(path_for(name)).status_code == 404, name
            assert client.post(path_for(name)).status_code == 404, name
member.refresh_from_db()
assert member.is_active and not Invitation.objects.exists()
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


def test_release_settings_close_the_admin_surface_and_sign_in(run_django, prototype_env, migrated_prototype):
    prefix = "FINANCE_TRACKER_RELEASE_"
    env = prototype_env | {prefix + name: value for name, value in {
        "SECRET_KEY": "synthetic-release-signing-key-for-admin-gate-" * 2,
        "ALLOWED_HOSTS": "finance.example.invalid",
        "CSRF_TRUSTED_ORIGINS": "https://finance.example.invalid",
        "DB_NAME": "synthetic_finance", "DB_USER": "synthetic_runtime",
        "DB_PASSWORD": "synthetic-db-password", "DB_HOST": "postgres",
        "STATIC_ROOT": str(Path(prototype_env["FINANCE_TRACKER_PROTOTYPE_DATABASE_PATH"]).parent / "static"),
    }.items()}
    run_django(ADMIN_SETUP + r'''
import finance_tracker.django_app.settings_release as release
assert release.ADMIN_SURFACE_ENABLED is False
superuser = User.objects.create_user("super@example.invalid", password, is_superuser=True)
def sign_in(address, secret=password):
    client = Client(HTTP_HOST="127.0.0.1")
    response = client.post("/login/", {"username": address, "password": secret})
    return response, "_auth_user_id" in client.session
with override_settings(ADMIN_SURFACE_ENABLED=release.ADMIN_SURFACE_ENABLED):
    wrong, _ = sign_in(member.email, "wrong-password")
    expected = list(wrong.context["form"].non_field_errors())
    for identity in (admin, superuser):
        response, signed = sign_in(identity.email)
        assert response.status_code == 200 and not signed, identity.email
        assert list(response.context["form"].non_field_errors()) == expected
    response, signed = sign_in(member.email)
    assert response.status_code == 302 and signed
''', env=env)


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


def test_admin_nav_requires_an_admin_on_an_open_surface(run_django, migrated_prototype):
    run_django(ADMIN_SETUP + r'''
superuser = User.objects.create_user("super@example.invalid", password, is_staff=True, is_superuser=True)
def nav(client):
    return 'href="/yonetim/' in client.get("/").content.decode()  # 403 or dashboard, both use base.html.
assert nav(as_admin)
assert not nav(signed_in(superuser)) and not nav(as_member)
with override_settings(ADMIN_SURFACE_ENABLED=False):
    assert not nav(as_admin)
''')
