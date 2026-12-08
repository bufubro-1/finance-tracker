"""Invitation, membership, health and throttle operations; raw tokens are returned, never stored."""

from datetime import timedelta
import hashlib
import secrets

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import Q
from django.views.decorators.debug import sensitive_variables

from ..services import utc_now
from .models import AuthThrottle, Invitation

# Owner-approved 2026-12-07 (DEC-031).
INVITATION_LIFETIME = timedelta(hours=72)
THROTTLE_WINDOW = timedelta(minutes=15)
THROTTLE_LIMITS = {"login-email": 5, "login-ip": 30, "reset-email": 3, "reset-ip": 20}

INVALID_INVITATION = "Davet bağlantısı geçersiz veya süresi dolmuş. Yeni bir davet isteyin."


class MembershipError(ValueError):
    """Fixed operator guidance only; never carries input."""


class SelfSuspensionError(MembershipError):
    pass


class LastAdminError(MembershipError):
    pass


class InvitationError(ValueError):
    pass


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
        # shortcut: decodes every session row, index sessions by user if membership grows large.
        Session.objects.filter(pk__in=[
            session.pk for session in Session.objects.iterator()
            if session.get_decoded().get("_auth_user_id") == str(user.pk)
        ]).delete()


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
        User.objects.create_user(email, password, is_staff=True)  # Unverified: no mail proved the address.


def health():
    """Operational counts only: no financial query and no exception text."""
    try:
        executor = MigrationExecutor(connection)
        users = get_user_model().objects.filter(is_staff=False)
        return {
            "database_ok": True,
            "migrations_pending": bool(executor.migration_plan(executor.loader.graph.leaf_nodes())),
            "active_members": users.filter(is_active=True).count(),
            "suspended_members": users.filter(is_active=False).count(),
            "active_admins": _active_admins().count(),
            "pending_invitations": pending_invitations().count(),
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
