"""Invitation, suspension and throttle writes; raw tokens are returned, never stored."""

from datetime import timedelta
import hashlib
import secrets

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction

from ..services import utc_now
from .models import AuthThrottle, Invitation

# Proposed values pending owner review (OQ-010).
INVITATION_LIFETIME = timedelta(hours=72)
THROTTLE_WINDOW = timedelta(minutes=15)
THROTTLE_LIMITS = {"login-email": 5, "login-ip": 30, "reset-email": 3, "reset-ip": 20}

INVALID_INVITATION = "Davet bağlantısı geçersiz veya süresi dolmuş. Yeni bir davet isteyin."


class MembershipError(ValueError):
    """Fixed operator guidance only; never carries input."""


class InvitationError(ValueError):
    pass


def normalize_email(email):
    return get_user_model().objects.normalize_email(email)


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _pending(email):
    return Invitation.objects.filter(email=email, used_at=None, revoked_at=None)


def issue_invitation(email, *, clock=utc_now):
    email = normalize_email(email)
    try:
        validate_email(email)
    except ValidationError:
        raise MembershipError("A valid email address is required.") from None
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


def revoke_invitation(email, *, clock=utc_now):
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


def suspend_user(email):
    with transaction.atomic():
        user = get_user_model().objects.select_for_update().filter(email=normalize_email(email)).first()
        if user is None:
            raise MembershipError("No member has that address; nothing changed.")
        user.is_active = False
        user.save(update_fields=["is_active"])
        # shortcut: decodes every session row, index sessions by user if membership grows large.
        Session.objects.filter(pk__in=[
            session.pk for session in Session.objects.iterator()
            if session.get_decoded().get("_auth_user_id") == str(user.pk)
        ]).delete()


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
