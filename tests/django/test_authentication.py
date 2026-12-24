"""TASK-025A/025B: P1-02 and scoped TC-053/055 authentication, recovery and session scenarios."""

import json
import pytest


AUTH_SETUP = r'''
import re
import secrets
import socket
def reject(*args, **kwargs):
    raise AssertionError("Unexpected external call")
socket.socket.connect = reject
import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.test import Client
from django.test.utils import setup_test_environment
setup_test_environment()
password = secrets.token_urlsafe(24)
user = get_user_model().objects.create_user("sample@example.invalid", password)
client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
def csrf(client, path="/login/"):
    page = client.get(path)
    assert page.status_code == 200
    return re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode())[1]
def login(client, **overrides):
    data = {"username": user.email, "password": password, "csrfmiddlewaretoken": csrf(client)}
    data.update(overrides)
    return client.post("/login/", data)
'''


def test_login_logout_session_rotation_and_cookie_replay(run_django, migrated_prototype):
    run_django(AUTH_SETUP + r'''
session = client.session
session["synthetic_marker"] = True
session.save()
old_key = session.session_key
response = login(client, username="  SAMPLE@Example.INVALID  ")
assert response.status_code == 302 and response.url == "/baslangic/"
cookie = client.cookies[settings.SESSION_COOKIE_NAME]
assert cookie.value != old_key and not Session.objects.filter(session_key=old_key).exists()
assert cookie["httponly"] and cookie["samesite"] == "Lax"
assert client.session["synthetic_marker"] is True
authenticated_cookie = cookie.value
for path in ("/", "/accounts/"):
    response = client.get(path)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert "Çıkış yap".encode() in response.content
assert client.get("/logout/").status_code == 405
assert client.get("/").status_code == 200
response = client.post("/logout/", {"csrfmiddlewaretoken": csrf(client, "/")})
assert response.status_code == 302 and response.url == "/login/"
assert not Session.objects.filter(session_key=authenticated_cookie).exists()
assert "_auth_user_id" not in client.session
for candidate in (client, Client(HTTP_HOST="127.0.0.1")):
    candidate.cookies[settings.SESSION_COOKIE_NAME] = authenticated_cookie
    for path in ("/", "/accounts/"):
        assert candidate.get(path).status_code == 302
''')


@pytest.mark.parametrize("case", ["wrong_password", "unknown_user", "inactive_user"])
def test_invalid_credentials_are_generic(run_django, migrated_prototype, case):
    run_django(AUTH_SETUP + "\ncase = " + json.dumps(case) + r'''
data = {}
if case == "wrong_password":
    data["password"] = secrets.token_urlsafe(24)
elif case == "unknown_user":
    data["username"] = "unknown@example.invalid"
else:
    user.is_active = False
    user.save()
response = login(client, **data)
assert response.status_code == 200
errors = response.context["form"].non_field_errors().as_data()
assert len(errors) == 1 and errors[0].code == "invalid_login"
assert str(errors[0].message) == str(response.context["form"].error_messages["invalid_login"])
assert "_auth_user_id" not in client.session
assert password not in response.content.decode()
assert data.get("password", password) not in response.content.decode()
assert b'role="alert"' in response.content
assert client.get("/").status_code == 302
''')


def test_login_fields_and_errors_are_accessible(run_django, migrated_prototype):
    run_django(AUTH_SETUP + r'''
response = client.get("/login/")
html = response.content.decode()
assert '<label for="id_username">E-posta:</label>' in html
assert '<label for="id_password">Şifre:</label>' in html
assert 'type="email"' in html and 'autocomplete="username"' in html
assert 'type="password"' in html and 'autocomplete="current-password"' in html
assert 'name="viewport"' in html and 'Yalnızca örnek veriler' in html
response = login(client, password=secrets.token_urlsafe(24))
assert 'value="sample@example.invalid"' in response.content.decode()
assert 'name="password"' in response.content.decode()
assert response.context["form"]["password"].value() is not None
# The form holds submitted input, but its PasswordInput must never render it.
assert response.context["form"]["password"].value() not in response.content.decode()
response = login(client, username="not-an-email", password="")
html = response.content.decode()
assert 'aria-invalid="true"' in html and 'id_username_error' in html
assert 'aria-describedby="id_username_error"' in html
assert 'role="alert"' in html
assert "_auth_user_id" not in client.session
''')


@pytest.mark.parametrize("destination, expected", [
    (None, "/baslangic/"),
    ("/accounts/?view=cards", "/accounts/?view=cards"),
    ("http://127.0.0.1/accounts/", "http://127.0.0.1/accounts/"),
    ("https://outside.example.invalid/", "/baslangic/"),
    ("//outside.example.invalid/", "/baslangic/"),
    ("///outside.example.invalid/", "/baslangic/"),
    (r"/\outside.example.invalid/", "/baslangic/"),
    ("javascript:alert(1)", "/baslangic/"),
    ("http://127.0.0.1.outside.example.invalid/", "/baslangic/"),
])
def test_login_safe_redirects(run_django, migrated_prototype, destination, expected):
    run_django(AUTH_SETUP + "\ndestination = " + repr(destination) +
               "\nexpected = " + repr(expected) + r'''
overrides = {} if destination is None else {"next": destination}
response = login(client, **overrides)
assert response.status_code == 302 and response.url == expected
''')


def test_get_next_is_preserved_and_logout_destination_is_fixed(run_django, migrated_prototype):
    run_django(AUTH_SETUP + r'''
page = client.get("/login/", {"next": "/accounts/?view=cards"})
assert page.context["next"] == "/accounts/?view=cards"
token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.content.decode())[1]
response = client.post("/login/", {
    "username": user.email, "password": password,
    "next": page.context["next"], "csrfmiddlewaretoken": token,
})
assert response.url == "/accounts/?view=cards"
for destination in ("/accounts/", "//outside.example.invalid/"):
    response = client.post("/logout/?next=" + destination, {
        "next": destination, "csrfmiddlewaretoken": csrf(client, "/"),
    })
    assert response.status_code == 302 and response.url == "/login/"
    assert login(client).status_code == 302
# An already signed-in user can visit login without an automatic redirect loop.
assert client.get("/login/?next=/login/").status_code == 200
''')


def test_csrf_enforcement_and_rotation(run_django, migrated_prototype):
    run_django(AUTH_SETUP + r'''
assert client.post("/login/", {"username": user.email, "password": password}).status_code == 403
token = csrf(client)
old_csrf_cookie = client.cookies["csrftoken"].value
data = {"username": user.email, "password": password, "csrfmiddlewaretoken": token}
assert client.post("/login/", dict(data, csrfmiddlewaretoken="invalid")).status_code == 403
for forged in (dict(data, username="PRIVATE-SENTINEL", csrfmiddlewaretoken="invalid"),
               {"username": "PRIVATE-SENTINEL", "password": "PRIVATE-SENTINEL"}):
    refused = client.post("/login/", forged)  # Bad token, then no token at all.
    page = refused.content.decode()
    assert refused.status_code == 403 and "no-store" in refused["Cache-Control"] and "Güvenlik doğrulaması başarısız" in page
    assert "PRIVATE-SENTINEL" not in page and "CSRF" not in page and "Origin" not in page
    assert page == client.post("/login/", {"x": "1"}).content.decode()  # One fixed body.
originated = client.post("/login/", data, HTTP_ORIGIN="http://outside.example.invalid")
assert originated.status_code == 403
assert "Origin checking failed" not in originated.content.decode() and "outside.example" not in originated.content.decode()
assert "_auth_user_id" not in client.session
assert client.post("/login/", data, HTTP_ORIGIN="http://127.0.0.1").status_code == 302
assert client.cookies["csrftoken"].value != old_csrf_cookie
assert client.post("/logout/", {"csrfmiddlewaretoken": token}).status_code == 403
assert client.post("/logout/").status_code == 403
assert client.post("/logout/", {"csrfmiddlewaretoken": "invalid"}).status_code == 403
token = csrf(client, "/")
assert client.post("/logout/", {"csrfmiddlewaretoken": token},
                   HTTP_ORIGIN="http://outside.example.invalid").status_code == 403
assert client.get("/").status_code == 200
assert client.post("/logout/", {"csrfmiddlewaretoken": token},
                   HTTP_ORIGIN="http://127.0.0.1").status_code == 302
assert client.get("/accounts/").status_code == 302
''')


def test_session_survives_process_restart(run_django, migrated_prototype, tmp_path):
    run_django(AUTH_SETUP + r'''
assert login(client).status_code == 302
from pathlib import Path
Path("synthetic-session").write_text(client.cookies[settings.SESSION_COOKIE_NAME].value)
''')
    run_django(r'''
import django
django.setup()
from pathlib import Path
from django.conf import settings
from django.test import Client
client = Client(HTTP_HOST="127.0.0.1")
client.cookies[settings.SESSION_COOKIE_NAME] = Path("synthetic-session").read_text()
assert client.get("/accounts/").status_code == 200
''')
    assert (tmp_path / "prototype.sqlite3").stat().st_mode & 0o077 == 0


def test_only_scoped_routes_exist(run_django, migrated_prototype):
    run_django(AUTH_SETUP + r'''
for path in ("/register/", "/signup/", "/password_change/", "/admin/",
             "/accounts/1/edit/", "/accounts/1/delete/"):
    assert client.get(path).status_code == 404
''')


RECOVERY_SETUP = AUTH_SETUP + r"""
from django.core import mail
from finance_tracker.django_app.identity import services
from finance_tracker.django_app.identity.models import AuthThrottle
user.email_verified = True
user.save()
def request_reset(address, client=client):
    return client.post("/password_reset/", {
        "email": address, "csrfmiddlewaretoken": csrf(client, "/password_reset/")})
def reset_path():
    return re.search(r"http://127\.0\.0\.1(/reset/\S+)", mail.outbox[-1].body)[1]
"""


def test_password_reset_mails_only_verified_active_addresses_with_one_response(run_django, migrated_prototype):
    run_django(RECOVERY_SETUP + r'''
User = get_user_model()
User.objects.create_user("unverified@example.invalid", password)
User.objects.create_user("suspended@example.invalid", password, email_verified=True, is_active=False)
responses = set()
for address in ("unverified@example.invalid", "suspended@example.invalid", "unknown@example.invalid"):
    response = request_reset(address)
    responses.add((response.status_code, response.url))
    assert not mail.outbox, address
response = request_reset("  SAMPLE@example.invalid ")
responses.add((response.status_code, response.url))
assert responses == {(302, "/password_reset/done/")}
assert [message.to for message in mail.outbox] == [[user.email]]
assert not mail.outbox[0].attachments
assert mail.outbox[0].subject == "Finance Tracker şifre sıfırlama"
assert "&" not in mail.outbox[0].body and "<" not in mail.outbox[0].body
assert client.get("/password_reset/done/").status_code == 200
assert client.post("/password_reset/", {"email": user.email}).status_code == 403
''')


def test_password_reset_is_single_use_and_kills_old_sessions(run_django, migrated_prototype):
    run_django(RECOVERY_SETUP + r'''
old = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
assert login(old).status_code == 302
assert request_reset(user.email).status_code == 302
link = reset_path()
response = client.get(link)
assert response.status_code == 302 and response.url.endswith("/set-password/")
form_url = response.url
for first, second in (("8302917465", "8302917465"), ("k7!q", "other")):
    page = client.post(form_url, {"new_password1": first, "new_password2": second,
                                  "csrfmiddlewaretoken": csrf(client, form_url)})
    html = page.content.decode().lower()
    assert page.context["form"].errors and "şifre" in html and "parola" not in html
new = secrets.token_urlsafe(24)
data = {"new_password1": new, "new_password2": new, "csrfmiddlewaretoken": csrf(client, form_url)}
response = client.post(form_url, data)
assert response.status_code == 302 and response.url == "/reset/done/"
assert client.get("/reset/done/").status_code == 200
assert "_auth_user_id" not in client.session
assert old.get("/").status_code == 302
assert login(client, password=password).status_code == 200
assert login(client, password=new).status_code == 302
replay = Client(HTTP_HOST="127.0.0.1").get(link)
assert replay.status_code == 200 and not replay.context["validlink"]
''')


def test_a_password_reset_holds_no_lock_while_it_hashes(run_django, migrated_prototype):
    """SQLite refuses at once to turn a read into a write when another connection has written meanwhile."""
    run_django(RECOVERY_SETUP + r'''
import threading
from unittest.mock import patch
from django.contrib.auth import base_user
from django.db import connection
from finance_tracker.django_app.models import UserSettings
other = get_user_model().objects.create_user("other@example.invalid", password)
signed_in = Client(HTTP_HOST="127.0.0.1")
signed_in.force_login(user)
def opened():
    browser = Client(HTTP_HOST="127.0.0.1", raise_request_exception=False)
    form_url = browser.get(link).url
    return lambda new: browser.post(form_url, {"new_password1": new, "new_password2": new})
def during_the_hash(submit, action):
    """Submit, and let another connection finish the action before the first new password is hashed."""
    real, box, started = base_user.make_password, [], []
    def run():
        try:
            box.append(action())
        except Exception as error:
            box.append(error)
        finally:
            connection.close()
    def hashed(raw):
        if not started:
            started.append(True)
            thread = threading.Thread(target=run)
            thread.start(); thread.join(30)
        return real(raw)
    with patch.object(base_user, "make_password", hashed):
        return submit(secrets.token_urlsafe(24)), box[0]
request_reset(user.email)
link = reset_path()
first, second = opened(), opened()
# An unrelated write commits.
response, row = during_the_hash(first, lambda: UserSettings.objects.create(owner=other, reporting_currency="USD", minor_unit_scale=2))
assert (response.status_code, getattr(row, "owner", row)) == (302, other), (response.status_code, row)
assert signed_in.get("/").status_code == 302  # the old session has ended
# Both uses of one link pass its check; the one that commits first wins.
user.refresh_from_db()
mail.outbox.clear(); request_reset(user.email)
link = reset_path()
first, second = opened(), opened()
new = secrets.token_urlsafe(24)
loser, winner = during_the_hash(first, lambda: second(new))
assert (loser.status_code, getattr(winner, "status_code", winner)) == (200, 302), (loser.status_code, winner)
assert not loser.context["validlink"] and loser.context["form"] is None
assert login(client, password=new).status_code == 302
''')


def test_expired_or_suspended_reset_link_is_rejected(run_django, migrated_prototype):
    run_django(RECOVERY_SETUP + r'''
request_reset(user.email)
link = reset_path()
with django.test.override_settings(PASSWORD_RESET_TIMEOUT=-1):
    assert not client.get(link).context["validlink"]
services.suspend_user(user.email)
assert not client.get(link).context["validlink"]
''')


def test_suspension_deletes_sessions_and_blocks_login(run_django, migrated_prototype):
    run_django(RECOVERY_SETUP + r'''
from django.core.management import call_command
other = get_user_model().objects.create_user("other@example.invalid", password)
bystander = Client(HTTP_HOST="127.0.0.1")
bystander.force_login(other)
assert login(client).status_code == 302
cookie = client.cookies[settings.SESSION_COOKIE_NAME].value
call_command("suspend_user", "SAMPLE@example.invalid", verbosity=0)
user.refresh_from_db()
assert not user.is_active and not Session.objects.filter(session_key=cookie).exists()
assert client.get("/").status_code == 302
assert login(client).status_code == 200 and "_auth_user_id" not in client.session
assert bystander.get("/").status_code == 200
''')


def test_login_throttle_blocks_even_correct_password_until_window_ends(run_django, migrated_prototype):
    run_django(RECOVERY_SETUP + r'''
for _ in range(services.THROTTLE_LIMITS["login-email"]):
    assert login(client, password="wrong").status_code == 200
blocked = login(client)
assert blocked.status_code == 200 and "_auth_user_id" not in client.session
errors = blocked.context["form"].non_field_errors().as_data()
assert [error.code for error in errors] == ["invalid_login"]
assert user.email not in str(list(AuthThrottle.objects.values()))
AuthThrottle.objects.update(window_start=django.utils.timezone.now() - services.THROTTLE_WINDOW)
assert login(client).status_code == 302
''')


def test_login_success_clears_email_counter_and_ip_limit_spans_emails(run_django, migrated_prototype):
    run_django(RECOVERY_SETUP + r'''
for _ in range(2):
    for _ in range(services.THROTTLE_LIMITS["login-email"] - 1):
        assert login(client, password="wrong").status_code == 200
    assert login(client).status_code == 302
    client = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
AuthThrottle.objects.all().delete()
for number in range(services.THROTTLE_LIMITS["login-ip"]):
    login(client, username=f"nobody{number}@example.invalid", password="wrong")
assert login(client).status_code == 200
elsewhere = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True, REMOTE_ADDR="192.0.2.7")
assert login(elsewhere).status_code == 302
''')


def test_password_reset_throttle_keeps_the_generic_response(run_django, migrated_prototype):
    run_django(RECOVERY_SETUP + r'''
limit = services.THROTTLE_LIMITS["reset-email"]
for _ in range(limit + 2):
    response = request_reset(user.email)
    assert (response.status_code, response.url) == (302, "/password_reset/done/")
assert len(mail.outbox) == limit
''')


def test_successful_reset_lifts_the_login_email_throttle(run_django, migrated_prototype):
    run_django(RECOVERY_SETUP + r'''
for _ in range(services.THROTTLE_LIMITS["login-email"]):
    login(client, password="wrong")
assert login(client).status_code == 200
request_reset(user.email)
form_url = client.get(reset_path()).url
new = secrets.token_urlsafe(24)
assert client.post(form_url, {"new_password1": new, "new_password2": new,
                              "csrfmiddlewaretoken": csrf(client, form_url)}).status_code == 302
assert login(client, password=new).status_code == 302
''')


def test_password_reset_address_limit_spans_emails(run_django, migrated_prototype):
    run_django(RECOVERY_SETUP + r'''
for number in range(services.THROTTLE_LIMITS["reset-ip"]):
    request_reset(f"nobody{number}@example.invalid")
response = request_reset(user.email)
assert (response.status_code, response.url) == (302, "/password_reset/done/") and not mail.outbox
elsewhere = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True, REMOTE_ADDR="192.0.2.7")
request_reset(user.email, client=elsewhere)
assert len(mail.outbox) == 1
''')


def test_application_has_no_superuser_path(run_django, migrated_prototype):
    run_django(AUTH_SETUP + r'''
try:
    get_user_model().objects.create_superuser("admin@example.invalid", password)
except ValueError:
    pass
else:
    raise AssertionError("Superuser was created")
''')


def test_remember_me_keeps_user_signed_in_until_sign_out_with_30_day_idle_limit(run_django, migrated_prototype):
    run_django(AUTH_SETUP + r'''
from datetime import timedelta
from django.utils import timezone
from django.core.management import call_command
thirty_days = settings.REMEMBER_SESSION_AGE
assert thirty_days == 30 * 24 * 60 * 60 and settings.SESSION_COOKIE_AGE == 12 * 60 * 60
assert 'id="id_remember"' in client.get("/login/").content.decode() and "Beni hatırla</label>" in client.get("/login/").content.decode()

# DEC-036: unchecked ends with the browser.
assert login(client).status_code == 302
cookie = client.cookies[settings.SESSION_COOKIE_NAME]
assert not cookie["max-age"] and not cookie["expires"]
assert client.session.get_expire_at_browser_close()
expiry = Session.objects.get(pk=cookie.value).expire_date
assert timezone.now() + timedelta(hours=11) < expiry <= timezone.now() + timedelta(hours=12)
Session.objects.filter(pk=cookie.value).update(expire_date=timezone.now() + timedelta(hours=1))
assert client.get("/").status_code == 200
assert Session.objects.get(pk=cookie.value).expire_date > timezone.now() + timedelta(hours=11)

# Checked: 30-day cookie, renewed by a later visit, replaced after sign-out.
remembered = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
assert login(remembered, remember="on").status_code == 302
cookie = remembered.cookies[settings.SESSION_COOKIE_NAME]
key = cookie.value
assert cookie["max-age"] == thirty_days and not remembered.session.get_expire_at_browser_close()
Session.objects.filter(pk=key).update(expire_date=timezone.now() + timedelta(days=1))
assert remembered.get("/").status_code == 200
assert Session.objects.get(pk=key).expire_date > timezone.now() + timedelta(days=29)
assert remembered.cookies[settings.SESSION_COOKIE_NAME]["max-age"] == thirty_days

# An unchecked re-login by the same signed-in User drops the remembered lifetime.
assert login(remembered).status_code == 302 and remembered.get("/").status_code == 200
assert not remembered.cookies[settings.SESSION_COOKIE_NAME]["max-age"]
assert remembered.session.get_expire_at_browser_close()
assert login(remembered, remember="on").status_code == 302

# Idle for over 30 days.
Session.objects.filter(pk=key).update(expire_date=timezone.now() - timedelta(seconds=1))
response = remembered.get("/")
assert response.status_code == 302 and response.url.startswith("/login/")

# Sign-out kills a remembered cookie; replaying it fails.
assert login(remembered, remember="on").status_code == 302
key = remembered.cookies[settings.SESSION_COOKIE_NAME].value
assert remembered.post("/logout/", {"csrfmiddlewaretoken": csrf(remembered, "/")}).status_code == 302
replay = Client(HTTP_HOST="127.0.0.1")
replay.cookies[settings.SESSION_COOKIE_NAME] = key
assert replay.get("/").status_code == 302

# Password change and suspension still end remembered sessions.
assert login(remembered, remember="on").status_code == 302
user.set_password(secrets.token_urlsafe(24))
user.save()
assert remembered.get("/").status_code == 302
user.set_password(password)
user.save()
assert login(remembered, remember="on").status_code == 302
call_command("suspend_user", user.email, verbosity=0)
assert remembered.get("/").status_code == 302
''')


def test_no_response_may_be_stored_whether_page_error_or_reset_form(run_django, migrated_prototype):
    run_django(AUTH_SETUP + r'''
from unittest.mock import patch
signed_in = Client(HTTP_HOST="127.0.0.1", raise_request_exception=False)
signed_in.force_login(user)
def fault(*args, **kwargs):
    raise RuntimeError("synthetic")
found = []
def check(response, status):
    found.append((response.request["PATH_INFO"], response.status_code == status, "no-store" in response.get("Cache-Control", "")))
check(signed_in.get("/accounts/999999/"), 404)
check(signed_in.get("/no-such-page/"), 404)
check(signed_in.get("/yonetim/"), 403)
check(signed_in.get("/", HTTP_HOST="other.example.invalid"), 400)
with patch("finance_tracker.django_app.views.report_list", fault):
    check(signed_in.get("/raporlar/"), 500)
for path in ("/password_reset/", "/password_reset/done/", "/reset/done/"):
    check(signed_in.get(path), 200)
assert all(status and private for _, status, private in found), found
''')
