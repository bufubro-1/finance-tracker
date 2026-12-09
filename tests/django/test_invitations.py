"""TASK-025B: TC-054 invitation lifecycle with synthetic identities only."""

import json

import pytest


INVITE_SETUP = r'''
import io
import logging
import re
import secrets
import socket
from datetime import timedelta
def reject(*args, **kwargs):
    raise AssertionError("Unexpected external call")
socket.socket.connect = reject
import django
django.setup()
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.test.utils import setup_test_environment
setup_test_environment()
from finance_tracker.django_app.identity.models import Invitation
from finance_tracker.django_app.identity import services
from finance_tracker.django_app.services import utc_now
User = get_user_model()
email = "invitee@example.invalid"
password = secrets.token_urlsafe(24)
client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
def accept(token, address=email, secret=None, confirm=None, client=client):
    page = client.get(f"/invite/{token}/")
    assert page.status_code == 200 and "no-store" in page["Cache-Control"]
    csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode())[1]
    return client.post(f"/invite/{token}/", {
        "email": address, "new_password1": secret or password,
        "new_password2": confirm or secret or password, "csrfmiddlewaretoken": csrf,
    })
def rejected(response):
    assert response.status_code == 200
    errors = response.context["form"].non_field_errors()
    assert list(errors) == [services.INVALID_INVITATION], list(errors)
'''


def test_valid_invitation_enrolls_the_intended_email_exactly_once(run_django, migrated_prototype):
    run_django(INVITE_SETUP + r'''
token = services.issue_invitation("  Invitee@Example.INVALID ")
assert "Yeni şifre (tekrar)" in client.get(f"/invite/{token}/").content.decode()
assert client.post(f"/invite/{token}/", {"email": email}).status_code == 403
rejected(accept(token, address="other@example.invalid"))
assert not User.objects.exists()
response = accept(token, address="INVITEE@example.invalid")
assert response.status_code == 302 and response.url == "/login/"
user = User.objects.get()
assert user.email == email and user.email_verified and user.is_active
assert not user.is_staff and not user.is_superuser and user.check_password(password)
invitation = Invitation.objects.get()
assert invitation.used_at and invitation.accepted_user == user
rejected(accept(token, secret=secrets.token_urlsafe(24)))
user.refresh_from_db()
assert User.objects.count() == 1 and user.check_password(password)
''')


@pytest.mark.parametrize("case", ["unknown", "expired", "revoked", "superseded", "existing_member"])
def test_unusable_invitations_share_one_generic_error(run_django, migrated_prototype, case):
    run_django(INVITE_SETUP + "\ncase = " + json.dumps(case) + r'''
if case == "expired":
    token = services.issue_invitation(email, clock=lambda: utc_now() - services.INVITATION_LIFETIME - timedelta(seconds=1))
else:
    token = services.issue_invitation(email)
if case == "unknown":
    token = secrets.token_urlsafe(32)
elif case == "revoked":
    assert services.revoke_invitation(email) == 1
elif case == "superseded":
    services.issue_invitation(email)
elif case == "existing_member":
    User.objects.create_user(email, secrets.token_urlsafe(24))
before = User.objects.count()
rejected(accept(token))
assert User.objects.count() == before
assert not Invitation.objects.filter(used_at__isnull=False).exists()
''')


def test_weak_or_mismatched_password_keeps_the_invitation_usable(run_django, migrated_prototype):
    run_django(INVITE_SETUP + r'''
token = services.issue_invitation(email)
for secret, confirm in (("12345678", None), (email, None), (password, password + "x")):
    response = accept(token, secret=secret, confirm=confirm)
    assert response.status_code == 200 and response.context["form"].errors
    assert secret not in response.content.decode().replace(email, "")
try:
    services.accept_invitation(token, email, "123")
except ValidationError:
    pass
else:
    raise AssertionError("Service accepted a weak password")
assert not User.objects.exists()
assert accept(token).status_code == 302
''')


def test_commands_print_the_link_once_and_never_store_or_log_the_token(run_django, migrated_prototype):
    result = run_django(INVITE_SETUP + r'''
log = io.StringIO()
logging.getLogger().addHandler(logging.StreamHandler(log))
out, err = io.StringIO(), io.StringIO()
call_command("issue_invitation", email, stdout=out, stderr=err)
token = re.search(r"/invite/([A-Za-z0-9_-]{40,})/", out.getvalue())[1]
assert out.getvalue().count(token) == 1 and not err.getvalue()
assert token not in str(list(Invitation.objects.values()))
assert accept(token).status_code == 302
# django.* loggers do not propagate, so inspect the real console handler's stderr.
plain = Client(HTTP_HOST="127.0.0.1")
assert plain.put(f"/invite/{token}/").status_code == 405
assert plain.get(f"/invite/{token}/x/").status_code == 404
for command, address in (("issue_invitation", email), ("issue_invitation", "PRIVATE-SENTINEL"),
                         ("revoke_invitation", email), ("suspend_user", "PRIVATE-SENTINEL@example.invalid")):
    try:
        call_command(command, address, stdout=out, stderr=err)
    except CommandError as error:
        assert "PRIVATE-SENTINEL" not in str(error) and token not in str(error)
    else:
        raise AssertionError(command + " accepted an invalid target")
assert token not in log.getvalue() and out.getvalue().count(token) == 1
call_command("issue_invitation", "second@example.invalid", stdout=out)
call_command("revoke_invitation", "second@example.invalid", stdout=out)
assert Invitation.objects.get(email="second@example.invalid").revoked_at
print(token)
''')
    token = result.stdout.strip().splitlines()[-1]
    assert "HTTP 405" in result.stderr and "HTTP 404" in result.stderr
    assert token not in result.stderr


def test_release_settings_refuse_to_issue_invitations(run_django, migrated_prototype):
    run_django(INVITE_SETUP + r'''
from django.test import override_settings
out, err = io.StringIO(), io.StringIO()
# The lock has no PostgreSQL driver, so select release the way the provisioning tests do.
with override_settings(SETTINGS_MODULE="finance_tracker.django_app.settings_release"):
    try:
        call_command("issue_invitation", "PRIVATE-SENTINEL@example.invalid", stdout=out, stderr=err)
    except CommandError as error:
        assert "PRIVATE-SENTINEL" not in str(error)
    else:
        raise AssertionError("Release issued an invitation")
assert not out.getvalue() and not err.getvalue() and not Invitation.objects.exists()
''')


def test_password_help_and_errors_say_sifre(run_django, migrated_prototype):
    run_django(INVITE_SETUP + r'''
token = services.issue_invitation(email)
pages = [client.get(f"/invite/{token}/")]
pages += [accept(token, secret=secret) for secret in (email, "k7!q", "password", "8302917465")]
pages.append(accept(token, confirm=password + "x"))
for page in pages:
    html = page.content.decode().lower()
    assert "şifre" in html and "parola" not in html
codes = set()
for page in pages[1:]:
    for errors in page.context["form"].errors.as_data().values():
        codes |= {error.code for error in errors}
assert codes == {"password_too_similar", "password_too_short", "password_too_common",
                 "password_entirely_numeric", "password_mismatch"}, codes
''')


def test_commands_do_not_create_a_missing_database(run_django, prototype_env):
    from pathlib import Path
    run_django(r'''
import django
django.setup()
from django.core.management import call_command
from django.core.management.base import CommandError
for command in ("issue_invitation", "revoke_invitation", "suspend_user"):
    try:
        call_command(command, "invitee@example.invalid")
    except CommandError as error:
        assert "migrations first" in str(error)
    else:
        raise AssertionError(command)
''')
    assert not Path(prototype_env["FINANCE_TRACKER_PROTOTYPE_DATABASE_PATH"]).exists()


def test_no_public_signup(run_django, migrated_prototype):
    run_django(INVITE_SETUP + r'''
for path in ("/signup/", "/register/", "/invite/"):
    assert client.get(path).status_code == 404
''')


def test_existing_member_address_is_refused_without_touching_pending_invitations(run_django, migrated_prototype):
    run_django(INVITE_SETUP + r'''
MEMBER_REFUSAL = "That address already belongs to a member; no invitation issued."
earlier = services.issue_invitation(email)  # Pending before the address became a member.
User.objects.create_user(email, password)
for address in (email, email.upper(), "Invitee@Example.Invalid"):
    try:
        services.issue_invitation(address)
    except services.MembershipError as error:
        assert str(error) == MEMBER_REFUSAL
    else:
        raise AssertionError("Invitation issued to an existing member")
    out, err = io.StringIO(), io.StringIO()
    try:
        call_command("issue_invitation", address, stdout=out, stderr=err)
    except CommandError as error:
        assert str(error) == MEMBER_REFUSAL  # Not the generic "database unavailable" refusal.
    else:
        raise AssertionError("Command issued an invitation to an existing member")
    assert not out.getvalue() and earlier not in err.getvalue() and "/invite/" not in err.getvalue()
invitation = Invitation.objects.get()  # No second row, and the earlier one is not revoked.
assert invitation.revoked_at is None and invitation.used_at is None
''')
