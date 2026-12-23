"""Invitation, membership, Admin MFA, health and throttle operations; raw tokens are returned, never stored."""

from datetime import timedelta
import hashlib
import secrets

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import Q
from django.views.decorators.debug import sensitive_variables

from ..models import JobOccurrence, ReportSchedule
from ..services import utc_now
from . import webauthn_adapter
from .models import AdminCredential, AdminEnrollmentCode, AuthThrottle, Invitation

# Owner-approved 2026-12-07 (DEC-031).
INVITATION_LIFETIME = timedelta(hours=72)
THROTTLE_WINDOW = timedelta(minutes=15)
THROTTLE_LIMITS = {
    "login-email": 5, "login-ip": 30, "reset-email": 3, "reset-ip": 20,
    "mfa-user": 5, "mfa-ip": 30, "enroll-email": 5, "enroll-ip": 30,
}
ENROLLMENT_LIFETIME = timedelta(minutes=15)  # DEC-034.

INVALID_INVITATION = "Davet bağlantısı geçersiz veya süresi dolmuş. Yeni bir davet isteyin."


class MembershipError(ValueError):
    """Fixed operator guidance only; never carries input."""


class SelfSuspensionError(MembershipError):
    pass


class LastAdminError(MembershipError):
    pass


class InvitationError(ValueError):
    pass


class MfaError(ValueError):
    """One generic rejection for every key or enrollment failure."""


def is_admin(user):
    """DEC-032: staff and never superuser; Admin is separate from financial Users."""
    return user.is_authenticated and user.is_active and user.is_staff and not user.is_superuser


def require_admin(user):
    if not is_admin(user):
        raise PermissionDenied


def _active_admins():
    return get_user_model().objects.filter(is_active=True, is_staff=True, is_superuser=False)


def normalize_email(email):
    return get_user_model().objects.normalize_email(email)


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _pending(email):
    return Invitation.objects.filter(email=email, used_at=None, revoked_at=None)


def _valid_email(email):
    email = normalize_email(email)
    try:
        validate_email(email)
    except ValidationError:
        raise MembershipError("A valid email address is required.") from None
    return email


def issue_invitation(email, *, clock=utc_now):
    """Operator command only (DEC-032): the web never sees a raw token."""
    email = _valid_email(email)
    token = secrets.token_urlsafe(32)
    now = clock()
    with transaction.atomic():
        if get_user_model().objects.filter(email__iexact=email).exists():
            raise MembershipError("That address already belongs to a member; no invitation issued.")
        _pending(email).update(revoked_at=now)  # One live link per address.
        Invitation.objects.create(
            email=email, token_hash=_digest(token), created_at=now, expires_at=now + INVITATION_LIFETIME,
        )
    return token


def pending_invitations(*, clock=utc_now):
    return Invitation.objects.filter(used_at=None, revoked_at=None, expires_at__gt=clock()).order_by("expires_at")


def revoke_invitation(email, *, actor=None, clock=utc_now):
    if actor is not None:
        require_admin(actor)
    return _pending(normalize_email(email)).update(revoked_at=clock())


def accept_invitation(token, email, password, *, clock=utc_now):
    """Enroll the invited address once; every unusable invitation raises the same error."""
    User = get_user_model()
    email = normalize_email(email)
    validate_password(password, User(email=email))
    now = clock()
    try:
        with transaction.atomic():
            invitation = _pending(email).select_for_update().filter(
                token_hash=_digest(token), expires_at__gt=now,
            ).first()
            if invitation is None:
                raise InvitationError
            user = User.objects.create_user(email, password, email_verified=True)
            invitation.used_at, invitation.accepted_user = now, user
            invitation.save(update_fields=["used_at", "accepted_user"])
    except IntegrityError:
        raise InvitationError from None
    return user


def _locked_member(email):
    user = get_user_model().objects.select_for_update().filter(email=normalize_email(email)).first()
    if user is None:
        raise MembershipError("No member has that address; nothing changed.")
    return user


def _end_sessions(user):
    """Delete the user's signed-in sessions and any login waiting for their key."""
    # shortcut: decodes every session row, index sessions by user if membership grows large.
    ended = []
    for session in Session.objects.iterator():
        data = session.get_decoded()
        if data.get("_auth_user_id") == str(user.pk) or data.get("mfa_pending", {}).get("user") == user.pk:
            ended.append(session.pk)
    Session.objects.filter(pk__in=ended).delete()


def suspend_user(email, *, actor=None):
    with transaction.atomic():
        # DEC-032 allows one Admin, so this protects it; locking in one order also covers extra rows.
        admins = set(_active_admins().select_for_update().order_by("pk").values_list("pk", flat=True))
        if actor is not None and actor.pk not in admins:
            raise PermissionDenied
        user = _locked_member(email)
        if actor is not None and user.pk == actor.pk:
            raise SelfSuspensionError("You cannot suspend yourself; nothing changed.")
        if admins == {user.pk}:
            raise LastAdminError("That is the last active Admin; nothing changed.")
        user.is_active = False
        user.save(update_fields=["is_active"])
        _end_sessions(user)


def reactivate_user(email, *, actor):
    require_admin(actor)
    with transaction.atomic():
        user = _locked_member(email)
        if user.is_staff or user.is_superuser:
            raise PermissionDenied  # DEC-032: Admin reactivation is operator-only.
        user.is_active = True
        user.save(update_fields=["is_active"])


@sensitive_variables("password")
def create_admin(email, password):
    """Operator bootstrap of the single Admin; an existing User is never promoted."""
    User = get_user_model()
    email = _valid_email(email)
    validate_password(password, User(email=email))
    with transaction.atomic():
        # With no Admin yet there is no user row to lock, so concurrent runs queue on one unique
        # row: PostgreSQL blocks the second here; SQLite lets only one of them write.
        # Lock row, not a throttle; its key has no ':' so it cannot collide with throttle keys.
        AuthThrottle.objects.select_for_update().get_or_create(
            key=_digest("create-admin"), defaults={"window_start": utc_now()},
        )
        if User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).exists():
            raise MembershipError("An Admin already exists; only one Admin is allowed. Nothing changed.")
        if User.objects.filter(email__iexact=email).exists():
            raise MembershipError("That address already belongs to a member; no Admin created.")
        user = User.objects.create_user(email, password, is_staff=True)  # Unverified: no mail proved the address.
        return issue_enrollment_code(user)


def mfa_verified(user, credential_pk):
    """An Admin session counts only while the key that started it still exists."""
    return is_admin(user) and AdminCredential.objects.filter(pk=credential_pk, user=user).exists()


def credential_ids(user):
    return list(user.admin_credentials.order_by("pk").values_list("credential_id", flat=True))


def issue_enrollment_code(user, *, clock=utc_now):
    """Operator commands only; the new code replaces any earlier one."""
    code = secrets.token_urlsafe(16)
    AdminEnrollmentCode.objects.update_or_create(user=user, defaults={
        "code_hash": _digest(code), "expires_at": clock() + ENROLLMENT_LIFETIME,
    })
    return code


@sensitive_variables("password", "code")
def check_enrollment(email, password, code, *, clock=utc_now):
    """Return (Admin, code digest) for a correct password and live code, else None."""
    user = authenticate(username=email, password=password)
    if user is None or not is_admin(user):
        return None
    row = AdminEnrollmentCode.objects.filter(user=user, expires_at__gt=clock()).first()
    if row is None or not secrets.compare_digest(row.code_hash, _digest(code)):
        return None
    return user, row.code_hash


def register_credential(user, response, challenge, *, code_hash=None, session_credential=None,
                        nickname="", clock=utc_now):
    """Store a new key, authorized by an enrollment code or by a key-verified session."""
    try:
        credential_id, public_key, sign_count = webauthn_adapter.verify_registration(response, challenge)
        with transaction.atomic():
            # Same row reset_admin_mfa locks, so a key cannot slip in behind a reset.
            get_user_model().objects.select_for_update().get(pk=user.pk)
            if code_hash is None:
                authorized = mfa_verified(user, session_credential)
            else:  # Conditional delete: exactly one request can consume the code.
                authorized, _ = AdminEnrollmentCode.objects.filter(
                    user=user, code_hash=code_hash, expires_at__gt=clock(),
                ).delete()
            if not authorized:
                raise MfaError
            AdminCredential.objects.create(
                user=user, credential_id=credential_id, public_key=public_key,
                sign_count=sign_count, nickname=nickname.strip()[:50], created_at=clock(),
            )
    except (webauthn_adapter.WebAuthnError, IntegrityError):
        raise MfaError from None


def verify_assertion(user, response, challenge, *, clock=utc_now):
    """Return this user's key that signed the challenge, with its counter advanced."""
    try:
        credential_id = webauthn_adapter.credential_id(response)
        with transaction.atomic():
            key = AdminCredential.objects.select_for_update().filter(
                user=user, credential_id=credential_id,
            ).first()
            if key is None:
                raise MfaError
            count = webauthn_adapter.verify_authentication(
                response, challenge, bytes(key.public_key), key.sign_count,
            )
            # A counter that does not advance suggests a cloned key; 0 and 0 means it never counts.
            if (count or key.sign_count) and count <= key.sign_count:
                raise MfaError
            key.sign_count, key.last_used_at = count, clock()
            key.save(update_fields=["sign_count", "last_used_at"])
    except webauthn_adapter.WebAuthnError:
        raise MfaError from None
    return key


def remove_credential(user, pk):
    """Remove one of several keys; return False for a key that is not this user's."""
    with transaction.atomic():
        keys = {key.pk: key for key in user.admin_credentials.select_for_update().order_by("pk")}
        if pk not in keys:
            return False
        if len(keys) == 1:
            raise MfaError  # Only reset_admin_mfa removes the last key.
        keys[pk].delete()
    return True


def reset_admin_mfa(email):
    """Operator lost-factor recovery (DEC-034): no keys, no sessions, one new code."""
    with transaction.atomic():
        user = _locked_member(email)
        if not user.is_staff or user.is_superuser:
            raise MembershipError("That address is not the Admin; nothing changed.")
        user.admin_credentials.all().delete()
        _end_sessions(user)
        code = issue_enrollment_code(user)
        clear_throttle("enroll-email", user.email)
        clear_throttle("mfa-user", user.pk)
    return code


def health():
    """Operational counts only: no financial query and no exception text."""
    try:
        executor = MigrationExecutor(connection)
        users = get_user_model().objects.filter(is_staff=False)
        pending = bool(executor.migration_plan(executor.loader.graph.leaf_nodes()))
        # Before their migration these tables are missing, which must not look like an unreachable database.
        jobs = {} if pending else {
            "active_schedules": ReportSchedule.objects.filter(enabled=True, paused_at__isnull=True).count(),
            "paused_schedules": ReportSchedule.objects.filter(paused_at__isnull=False).count(),
            "failed_reports": JobOccurrence.objects.filter(kind="report", status="failed").count(),
            "failed_reminders": JobOccurrence.objects.filter(kind="reminder", status="failed").count(),
            "uncertain_reminders": JobOccurrence.objects.filter(kind="reminder", status="uncertain").count(),
        }
        return {
            "database_ok": True,
            "migrations_pending": pending,
            "active_members": users.filter(is_active=True).count(),
            "suspended_members": users.filter(is_active=False).count(),
            "active_admins": _active_admins().count(),
            "pending_invitations": pending_invitations().count(),
            **jobs,
        }
    except DatabaseError:
        return {"database_ok": False}


def throttle_allows(scope, identity, *, clock=utc_now):
    """Record one attempt in a fixed window and report whether it is within the limit."""
    now = clock()
    with transaction.atomic():
        row, _ = AuthThrottle.objects.select_for_update().get_or_create(
            key=_digest(f"{scope}:{identity}"), defaults={"window_start": now},
        )
        if now - row.window_start >= THROTTLE_WINDOW:
            row.window_start, row.count = now, 0
        row.count += 1
        row.save()
    return row.count <= THROTTLE_LIMITS[scope]


def clear_throttle(scope, identity):
    AuthThrottle.objects.filter(key=_digest(f"{scope}:{identity}")).delete()
