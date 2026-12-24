"""TASK-027: TC-056 Admin MFA and recovery; synthetic identities, no browser or network."""

MFA_SETUP = r'''
import io
import json
import re
import secrets
import socket
from datetime import timedelta
from unittest.mock import patch
def reject(*args, **kwargs):
    raise AssertionError("Unexpected external call")
socket.socket.connect = reject
import django
django.setup()
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.test.utils import setup_test_environment
setup_test_environment()
from finance_tracker.django_app.identity import services, webauthn_adapter
from finance_tracker.django_app.identity.models import AdminCredential, AdminEnrollmentCode
from finance_tracker.django_app.services import utc_now
User = get_user_model()
password = secrets.token_urlsafe(24)
admin = User.objects.create_user("admin@example.invalid", password, is_staff=True)
member = User.objects.create_user("member@example.invalid", password, email_verified=True)

# Fake at the adapter boundary: a response names its key, the challenge it signed and a counter.
def fake_registration(response, challenge):
    data = json.loads(response)
    if data["challenge"] != challenge:
        raise webauthn_adapter.WebAuthnError
    return data["id"], b"synthetic-public-key", data.get("count", 0)
def fake_authentication(response, challenge, public_key, sign_count):
    data = json.loads(response)
    if data["challenge"] != challenge or data.get("bad"):
        raise webauthn_adapter.WebAuthnError
    return data.get("count", 0)
webauthn_adapter.verify_registration = fake_registration
webauthn_adapter.verify_authentication = fake_authentication

def browser():
    return Client(HTTP_HOST="127.0.0.1")
def signed_in(client):
    return client.session.get("_auth_user_id")
def options(response):
    match = re.search(r'<script id="webauthn-options" type="application/json">(.*?)</script>',
                      response.content.decode(), re.S)
    assert match, response.status_code
    return json.loads(match.group(1))
def answer(challenge, key="key1", **extra):
    return json.dumps({"id": key, "challenge": challenge, **extra})
def add_key(user=admin, key="key1", count=0):
    return AdminCredential.objects.create(
        user=user, credential_id=key, public_key=b"synthetic-public-key",
        sign_count=count, created_at=utc_now())
def password_step(client, user=admin, secret=password):
    return client.post("/login/", {"username": user.email, "password": secret})
def challenge_for(client):
    return options(client.get("/login/anahtar/"))["challenge"]
def log_in(key="key1", **extra):
    client = browser()
    assert password_step(client).url == "/login/anahtar/"
    response = client.post("/login/anahtar/", {"credential": answer(challenge_for(client), key, **extra)})
    assert response.status_code == 302 and response.url == "/yonetim/", response.status_code
    return client
def enroll_step(client, code, address=admin.email, secret=password):
    return client.post("/login/anahtar-kaydi/", {"email": address, "password": secret, "code": code})
def finish_enrollment(client, challenge, key="key1"):
    return client.post("/login/anahtar-kaydi/", {"credential": answer(challenge, key)})
def age(client, key, seconds):
    session = client.session
    value = session[key]
    session[key] = {**value, "expires": value["expires"] - seconds} if key != "mfa_at" else value - seconds
    session.save()
def keys_page(client):
    return client.get("/yonetim/anahtarlar/")
ADMIN_PATHS = ("/yonetim/", "/yonetim/davetler/", "/yonetim/saglik/", "/yonetim/anahtarlar/")
FINANCIAL_PATHS = ("/", "/accounts/", "/accounts/create/")
'''


def test_password_alone_authenticates_no_admin(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
# No keys: the same generic refusal as a wrong password, and superusers never sign in.
wrong = password_step(browser(), secret="wrong-password")
expected = list(wrong.context["form"].non_field_errors())
superuser = User.objects.create_user("super@example.invalid", password, is_staff=True, is_superuser=True)
for user in (admin, superuser):
    client = browser()
    response = password_step(client, user)
    assert response.status_code == 200 and not signed_in(client) and "mfa_pending" not in client.session
    assert list(response.context["form"].non_field_errors()) == expected
    assert client.get("/login/anahtar/").url == "/login/"

add_key()
client = browser()
client.force_login(member)  # A previous session in this browser must not survive.
before = client.session.session_key
response = password_step(client)
assert response.status_code == 302 and response.url == "/login/anahtar/" and not signed_in(client)
assert client.session.session_key != before and set(client.session.keys()) == {"mfa_pending"}
assert set(client.session["mfa_pending"]) == {"user", "hash", "expires"}
anonymous = browser()
session = anonymous.session
session["planted"] = 1
session.save()
anonymous.cookies["sessionid"] = session.session_key
password_step(anonymous)
assert anonymous.session.session_key != session.session_key
for path in ADMIN_PATHS + FINANCIAL_PATHS:
    response = client.get(path)
    assert response.status_code == 302 and response.url.startswith("/login/?next="), (path, response.status_code)

# An authenticated Admin session without a verified key (older session) reaches nothing.
stale = browser()
stale.force_login(admin)
for path in ADMIN_PATHS:
    assert stale.get(path).status_code == 403, path
assert 'href="/yonetim/' not in stale.get("/").content.decode()
assert stale.post(f"/yonetim/uyeler/{member.pk}/askiya-al/").status_code == 403
member.refresh_from_db()
assert member.is_active

client = browser()
response = password_step(client, member)
assert response.status_code == 302 and response.url == "/baslangic/" and signed_in(client) == str(member.pk)
''')


def test_assertion_starts_the_session_and_challenges_are_single_use(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
key = add_key()
client = browser()
password_step(client)
page = client.get("/login/anahtar/")
assert "no-store" in page["Cache-Control"]
assert options(page)["rpId"] == "localhost" and options(page)["allowCredentials"][0]["id"] == "key1"
first = options(page)["challenge"]
before = client.session.session_key

# A failed verification consumes the challenge: the right answer to it is now refused.
assert client.post("/login/anahtar/", {"credential": answer(first, bad=True)}).status_code == 400
assert client.session.get("mfa_challenge", {}).get("value") != first
assert client.post("/login/anahtar/", {"credential": answer(first)}).status_code == 400
for junk in ("", "not-json", "[]", '{"id": 5}'):
    assert client.post("/login/anahtar/", {"credential": junk}).status_code == 400, junk
assert not signed_in(client)
services.clear_throttle("mfa-user", admin.pk)

response = client.post("/login/anahtar/", {"credential": answer(challenge_for(client), count=3)})
assert response.status_code == 302 and response.url == "/yonetim/"
assert signed_in(client) == str(admin.pk) and client.session.session_key != before
assert "mfa_pending" not in client.session and "mfa_challenge" not in client.session
for path in ADMIN_PATHS:
    assert client.get(path).status_code == 200, path
for path in FINANCIAL_PATHS:
    assert client.get(path).status_code == 403, path
key.refresh_from_db()
assert key.sign_count == 3 and key.last_used_at

# Replaying an accepted response against a later challenge fails.
again = browser()
password_step(again)
challenge_for(again)
assert again.post("/login/anahtar/", {"credential": answer(first, count=4)}).status_code == 400
# Counter regression and a key that is not this Admin's are refused.
add_key(member, "member-key")
for response in (dict(count=3), dict(count=2), dict(count=0), dict(key="member-key", count=9),
                 dict(key="unknown", count=9)):
    services.clear_throttle("mfa-user", admin.pk)
    answered = answer(challenge_for(again), **response)
    assert again.post("/login/anahtar/", {"credential": answered}).status_code == 400, response
assert not signed_in(again)
''')


def test_zero_counter_passkeys_and_ceremony_challenges_stay_separate(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
add_key()
log_in()
client = log_in()  # 0 stored, 0 reported: synced passkeys never count.
try:
    add_key(member, "key1")
except Exception as error:
    assert type(error).__name__ == "IntegrityError"
else:
    raise AssertionError("Credential id shared between users")
# A registration challenge never satisfies an assertion, and the reverse.
registration = options(keys_page(client))["challenge"]
other = browser()
password_step(other)
login_challenge = challenge_for(other)
assert other.post("/login/anahtar/", {"credential": answer(registration)}).status_code == 400 and not signed_in(other)
assert client.post("/yonetim/anahtarlar/", {"credential": answer(login_challenge, "key9")}).status_code == 400
assert AdminCredential.objects.count() == 1
''')


def test_no_other_path_signs_an_admin_in(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
add_key()
User.objects.filter(pk=admin.pk).update(email_verified=True)
admin.refresh_from_db()
client = browser()
path = f"/reset/{urlsafe_base64_encode(force_bytes(admin.pk))}/{default_token_generator.make_token(admin)}/"
form_path = client.get(path).url
new = secrets.token_urlsafe(24)
response = client.post(form_path, {"new_password1": new, "new_password2": new})
assert response.status_code == 302 and response.url == "/reset/done/" and not signed_in(client)
assert client.get("/yonetim/").status_code == 302

token = services.issue_invitation("invitee@example.invalid")
client = browser()
response = client.post(f"/invite/{token}/", {
    "email": "invitee@example.invalid", "new_password1": new, "new_password2": new,
    "is_staff": "1", "is_superuser": "1"})
assert response.status_code == 302 and not signed_in(client)
assert not User.objects.get(email="invitee@example.invalid").is_staff
''')


def test_pending_login_and_challenge_expire(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
add_key()
def pending():
    client = browser()
    password_step(client)
    return client, challenge_for(client)
def refused(client, challenge):
    client.post("/login/anahtar/", {"credential": answer(challenge)})
    assert not signed_in(client)
client, challenge = pending()
age(client, "mfa_challenge", 301)
refused(client, challenge)
client, challenge = pending()
age(client, "mfa_pending", 301)
refused(client, challenge)
assert client.get("/login/anahtar/").url == "/login/"
client, challenge = pending()
User.objects.filter(pk=admin.pk).update(is_active=False)
refused(client, challenge)
User.objects.filter(pk=admin.pk).update(is_active=True)
client, challenge = pending()
admin.set_password(password + "-changed")
admin.save()
refused(client, challenge)
''')


def test_enrollment_needs_password_and_a_live_single_use_code(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
def refused(response):
    assert response.status_code == 200 and not AdminCredential.objects.exists(), response.status_code
    assert b"webauthn-options" not in response.content
    return list(response.context["form"].non_field_errors())
code = services.issue_enrollment_code(admin)
row = AdminEnrollmentCode.objects.get()
assert row.code_hash != code and code not in str(row.__dict__)
member_code = services.issue_enrollment_code(member)  # Never usable: not an Admin.
messages = [refused(enroll_step(browser(), code, secret="wrong-password")),
            refused(enroll_step(browser(), "wrong-code")),
            refused(enroll_step(browser(), member_code)),
            refused(enroll_step(browser(), member_code, address=member.email))]
response = enroll_step(browser(), "")
assert response.status_code == 200 and not AdminCredential.objects.exists()
assert all(message == messages[0] for message in messages)

services.clear_throttle("enroll-email", admin.email)
expired = services.issue_enrollment_code(admin, clock=lambda: utc_now() - timedelta(minutes=16))
assert refused(enroll_step(browser(), expired)) == messages[0]
assert refused(enroll_step(browser(), code)) == messages[0]  # Replaced by the newer code.

# The code can expire between the form and the key.
services.clear_throttle("enroll-email", admin.email)
code = services.issue_enrollment_code(admin)
client = browser()
challenge = options(enroll_step(client, code))["challenge"]
AdminEnrollmentCode.objects.filter(user=admin).update(expires_at=utc_now())
assert finish_enrollment(client, challenge).status_code == 400 and not AdminCredential.objects.exists()

# A wrong answer consumes the challenge but not the code.
code = services.issue_enrollment_code(admin)
client = browser()
challenge = options(enroll_step(client, code))["challenge"]
assert finish_enrollment(client, "forged").status_code == 400
assert finish_enrollment(client, challenge).status_code == 400 and not AdminCredential.objects.exists()
assert finish_enrollment(browser(), challenge).status_code == 400  # No form step in this browser.

first, second = browser(), browser()
first_challenge = options(enroll_step(first, code))["challenge"]
second_challenge = options(enroll_step(second, code))["challenge"]
response = finish_enrollment(first, first_challenge)
assert response.status_code == 302 and response.url == "/login/" and not signed_in(first)
assert AdminCredential.objects.get().user == admin
assert finish_enrollment(second, second_challenge, "key2").status_code == 400
services.clear_throttle("enroll-email", admin.email)
response = enroll_step(browser(), code)
assert response.status_code == 200 and b"webauthn-options" not in response.content
assert AdminCredential.objects.count() == 1
log_in()

# Race: the code is consumed by another request while this one is verifying.
code = services.issue_enrollment_code(admin)
client = browser()
challenge = options(enroll_step(client, code))["challenge"]
def racing(response, expected):
    AdminEnrollmentCode.objects.filter(user=admin).delete()
    return fake_registration(response, expected)
with patch.object(webauthn_adapter, "verify_registration", racing):
    assert finish_enrollment(client, challenge, "key3").status_code == 400
assert AdminCredential.objects.count() == 1
''')


def test_verified_admin_adds_a_second_key(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
add_key()
client = log_in()
page = client.get("/yonetim/anahtarlar/")
assert options(page)["excludeCredentials"][0]["id"] == "key1" and 'href="/yonetim/anahtarlar/"' in page.content.decode()
challenge = options(page)["challenge"]
assert client.post("/yonetim/anahtarlar/", {"credential": answer("forged", "key2")}).status_code == 400
assert client.post("/yonetim/anahtarlar/", {"credential": answer(challenge, "key2")}).status_code == 400
challenge = options(client.get("/yonetim/anahtarlar/"))["challenge"]
response = client.post("/yonetim/anahtarlar/", {"credential": answer(challenge, "key2"), "nickname": "Yedek"})
assert response.status_code == 302 and AdminCredential.objects.filter(user=admin).count() == 2
assert "Yedek" in client.get("/yonetim/anahtarlar/").content.decode()
challenge = options(client.get("/yonetim/anahtarlar/"))["challenge"]
assert client.post("/yonetim/anahtarlar/", {"credential": answer(challenge, "key2")}).status_code == 400
log_in("key2")

first, second = AdminCredential.objects.order_by("pk")
# Older than the step-up window: no options to register and no write until a key is used again.
challenge = options(keys_page(client))["challenge"]
age(client, "mfa_at", 301)
page = keys_page(client)
assert "rpId" in options(page) and "rp" not in options(page)
assert client.post("/yonetim/anahtarlar/", {"credential": answer(challenge, "key3")}).status_code == 403
assert client.post(f"/yonetim/anahtarlar/{second.pk}/sil/").status_code == 403
assert AdminCredential.objects.count() == 2
assert client.post("/yonetim/anahtarlar/dogrula/", {"credential": answer("forged")}).status_code == 400
step_up = options(keys_page(client))["challenge"]
assert client.get("/yonetim/anahtarlar/dogrula/").status_code == 405
assert client.post("/yonetim/anahtarlar/dogrula/", {"credential": answer(step_up)}).status_code == 302
assert "rp" in options(keys_page(client))

assert client.get(f"/yonetim/anahtarlar/{second.pk}/sil/").status_code == 405
assert client.post("/yonetim/anahtarlar/999999/sil/").status_code == 404
assert client.post(f"/yonetim/anahtarlar/{second.pk}/sil/").status_code == 302
assert list(AdminCredential.objects.all()) == [first]
assert client.post(f"/yonetim/anahtarlar/{first.pk}/sil/").status_code == 400
assert list(AdminCredential.objects.all()) == [first] and keys_page(client).status_code == 200

# Removing the key this session signed in with ends it, and every session bound to that key.
spare = add_key(key="spare001")
other = log_in()
response = client.post(f"/yonetim/anahtarlar/{first.pk}/sil/")
assert response.status_code == 302 and response.url == "/login/" and not signed_in(client)
assert list(AdminCredential.objects.all()) == [spare]
assert other.get("/yonetim/").status_code == 403
log_in("spare001")
''')


def test_admin_session_always_ends_with_the_browser_even_if_remember_is_posted(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
add_key()
client = browser()
assert client.post("/login/", {"username": admin.email, "password": password, "remember": "on"}).url == "/login/anahtar/"
response = client.post("/login/anahtar/", {"credential": answer(challenge_for(client))})
assert response.status_code == 302 and signed_in(client)
cookie = client.cookies["sessionid"]
assert not cookie["max-age"] and not cookie["expires"] and client.session.get_expire_at_browser_close()
assert client.get("/yonetim/").status_code == 200
from django.utils import timezone
assert Session.objects.get(pk=cookie.value).expire_date <= timezone.now() + timedelta(hours=12)
''')


def test_reset_admin_mfa_ends_sessions_and_recovers_without_finance(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
add_key()
as_admin, second_client = log_in(), log_in()
pending = browser()
password_step(pending)
as_member = browser()
as_member.force_login(member)
assert as_admin.get("/yonetim/").status_code == 200
member_key = add_key(member, "member-key")

def reset(address):
    output = io.StringIO()
    call_command("reset_admin_mfa", address, stdout=output)
    return output.getvalue()
for address in (member.email, "nobody@example.invalid"):
    try:
        reset(address)
    except CommandError:
        pass
    else:
        raise AssertionError("Reset accepted a non-Admin")
assert as_member.get("/").status_code == 200 and AdminCredential.objects.count() == 2

sessions = (as_admin.session.session_key, second_client.session.session_key, pending.session.session_key)
output = reset(" ADMIN@example.invalid ")
code = re.search(r"Enrollment code: (\S+)", output).group(1)
assert not Session.objects.filter(pk__in=sessions).exists()
for client in (as_admin, second_client):
    response = client.get("/yonetim/")
    assert response.status_code == 302 and response.url.startswith("/login/")
assert list(AdminCredential.objects.all()) == [member_key]
assert as_member.get("/").status_code == 200
admin.refresh_from_db()
assert admin.check_password(password) and admin.is_staff and not admin.is_superuser

client = browser()
assert finish_enrollment(client, options(enroll_step(client, code))["challenge"], "new-key").status_code == 302
recovered = log_in("new-key")
for path in FINANCIAL_PATHS:
    assert recovered.get(path).status_code == 403, path

# A session whose key no longer exists is refused even if its row survived.
AdminCredential.objects.filter(user=admin).delete()
assert recovered.get("/yonetim/").status_code == 403
''')


def test_assertion_and_enrollment_attempts_are_throttled(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
add_key()
client = browser()
password_step(client)
for _ in range(5):
    assert client.post("/login/anahtar/", {"credential": answer("x")}).status_code == 400
password_step(client)  # A fresh password step does not reset the key throttle.
assert client.post("/login/anahtar/", {"credential": answer(challenge_for(client))}).status_code == 400
assert not signed_in(client)

code = services.issue_enrollment_code(admin)
for _ in range(5):
    enroll_step(browser(), "wrong-code")
response = enroll_step(browser(), code)
assert response.status_code == 200 and b"webauthn-options" not in response.content
''')


def test_create_admin_prints_an_enrollment_code_once(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
admin.delete()
output = io.StringIO()
with patch("getpass.getpass", side_effect=[password, password]):
    call_command("create_admin", "ops@example.invalid", stdout=output)
code = re.search(r"Enrollment code: (\S+)", output.getvalue()).group(1)
client = browser()
assert b"webauthn-options" in enroll_step(client, code, address="ops@example.invalid").content
''')


def test_real_library_round_trip_through_the_adapter(run_django, migrated_prototype):
    """A software authenticator, so an adapter/library mismatch fails here rather than in a browser."""
    run_django(r'''
import hashlib, json
import django
django.setup()
import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import bytes_to_base64url as b64
from finance_tracker.django_app.identity import webauthn_adapter as adapter
from finance_tracker.django_app.identity.models import User

key = ec.generate_private_key(ec.SECP256R1())
numbers = key.public_key().public_numbers()
cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: numbers.x.to_bytes(32), -3: numbers.y.to_bytes(32)})
raw_id = b"synthetic-credential"
rp_hash = hashlib.sha256(b"localhost").digest()
def client_data(kind, challenge):
    return json.dumps({"type": kind, "challenge": challenge, "origin": "http://localhost:8000"}).encode()
def credential(**response):
    return json.dumps({"id": b64(raw_id), "rawId": b64(raw_id), "type": "public-key", "response": response})

user = User(pk=7, email="admin@example.invalid")
options, challenge = adapter.registration_options(user, [])
assert options["rp"]["id"] == "localhost" and options["challenge"] == challenge
auth_data = rp_hash + bytes([0x41]) + (0).to_bytes(4) + bytes(16) + len(raw_id).to_bytes(2) + raw_id + cose
registration = credential(
    clientDataJSON=b64(client_data("webauthn.create", challenge)),
    attestationObject=b64(cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth_data})))
credential_id, public_key, count = adapter.verify_registration(registration, challenge)
assert credential_id == b64(raw_id) == adapter.credential_id(registration) and count == 0

options, challenge = adapter.authentication_options([credential_id])
assert options["allowCredentials"][0]["id"] == credential_id
signed = rp_hash + bytes([0x01]) + (1).to_bytes(4)
data = client_data("webauthn.get", challenge)
assertion = credential(
    clientDataJSON=b64(data), authenticatorData=b64(signed),
    signature=b64(key.sign(signed + hashlib.sha256(data).digest(), ec.ECDSA(hashes.SHA256()))))
assert adapter.verify_authentication(assertion, challenge, public_key, count) == 1

def refused(call):
    try:
        call()
    except adapter.WebAuthnError:
        return
    raise AssertionError("accepted")
other = adapter.authentication_options([credential_id])[1]
refused(lambda: adapter.verify_authentication(assertion, other, public_key, count))
refused(lambda: adapter.verify_authentication(assertion, challenge, public_key, 1))
refused(lambda: adapter.verify_registration(registration, other))
for junk in ("", "not-json", "[]", "{}", '{"id": 5}', '{"id": "x", "response": 1}'):
    refused(lambda: adapter.verify_registration(junk, challenge))
    refused(lambda: adapter.verify_authentication(junk, challenge, public_key, 0))
    if junk != '{"id": "x", "response": 1}':
        refused(lambda: adapter.credential_id(junk))
''')


def test_system_check_requires_a_usable_relying_party(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
from django.core.management.base import SystemCheckError
from django.test import override_settings
call_command("check", stdout=io.StringIO())
from finance_tracker.django_app import settings_common
assert settings_common.WEBAUTHN_RP_ID == "" and settings_common.WEBAUTHN_ORIGIN == ""
for rp_id, origin in (("", "https://finance.example.invalid"), ("finance.example.invalid", ""),
                      ("other.example.invalid", "https://finance.example.invalid"),
                      ("finance.example.invalid", "http://finance.example.invalid")):
    with override_settings(WEBAUTHN_RP_ID=rp_id, WEBAUTHN_ORIGIN=origin):
        try:
            call_command("check", stdout=io.StringIO())
        except SystemCheckError as error:
            assert "identity.E001" in str(error), error
        else:
            raise AssertionError((rp_id, origin))
''')


def test_refused_reset_changes_nothing(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
add_key()
member_key = add_key(member, "member-key")
as_admin = log_in()
as_member = browser()
as_member.force_login(member)
code = services.issue_enrollment_code(admin)
def state():
    return (sorted(AdminCredential.objects.values_list("pk", "user_id", "sign_count")),
            sorted(Session.objects.values_list("pk", "session_data")),
            sorted(AdminEnrollmentCode.objects.values_list("pk", "user_id", "code_hash", "expires_at")),
            sorted(User.objects.values_list("pk", "is_active", "is_staff", "password")))
before = state()
for address, reason in ((member.email, "not the Admin"), (member.email.upper(), "not the Admin"),
                        ("nobody@example.invalid", "No member has that address")):
    for call in (lambda: services.reset_admin_mfa(address),
                 lambda: call_command("reset_admin_mfa", address, stdout=io.StringIO())):
        try:
            call()
        except (services.MembershipError, CommandError) as error:
            assert reason in str(error) and address.lower() not in str(error).lower() and code not in str(error)
        else:
            raise AssertionError("Reset accepted a non-Admin")
        assert state() == before
assert as_admin.get("/yonetim/").status_code == 200 and as_member.get("/").status_code == 200
''')


def test_a_key_of_another_user_counts_nowhere(run_django, migrated_prototype):
    run_django(MFA_SETUP + r'''
# DEC-032 allows one Admin; a second one, written through the ORM, shows that each key belongs to its user.
second = User.objects.create_user("second@example.invalid", password, is_staff=True)
own, spare, foreign, members = add_key(), add_key(key="key2"), add_key(second, "key3"), add_key(member, "key4")
def keys(): return set(AdminCredential.objects.values_list("pk", flat=True))
everything = keys()
assert services.mfa_verified(admin, own.pk) and services.mfa_verified(second, foreign.pk)
for key in (foreign.pk, members.pk, 999999, None):
    assert not services.mfa_verified(admin, key), key
assert not services.mfa_verified(member, members.pk)  # a key makes nobody an Admin
client = log_in()
assert keys_page(client).status_code == 200
answers = [client.post(f"/yonetim/anahtarlar/{pk}/sil/") for pk in (foreign.pk, members.pk, 999999)]
def body(response): return re.sub(rb'csrfmiddlewaretoken" value="[^"]+"', b"", response.content)
assert {r.status_code for r in answers} == {404} and len({body(r) for r in answers}) == 1
assert not services.remove_credential(admin, foreign.pk) and not services.remove_credential(second, own.pk)
assert keys() == everything
# The key step of a login and a running session accept the user's own key only.
stranger = browser()
password_step(stranger)
refused = stranger.post("/login/anahtar/", {"credential": answer(challenge_for(stranger), "key3")})
assert refused.status_code == 400 and not signed_in(stranger)
session = client.session
session["mfa_credential"] = foreign.pk
session.save()
assert keys_page(client).status_code == client.post(f"/yonetim/anahtarlar/{spare.pk}/sil/").status_code == 403
assert keys() == everything
''')
