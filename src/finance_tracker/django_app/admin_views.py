"""DEC-032 membership and health pages behind DEC-034 MFA; no financial queries and no identity editing."""

from functools import wraps

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from .identity import services as identity
from .identity.models import Invitation


def _verified(request):
    session = getattr(request, "session", None)
    user = getattr(request, "user", None)
    return bool(user and session is not None
                and identity.mfa_verified(user, session.get("mfa_credential")))


def admin_only(view):
    @never_cache
    @login_required
    @wraps(view)
    def authorized(request, *args, **kwargs):
        if not _verified(request):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return authorized


def navigation(request):
    """Context processor: the Admin nav appears only where its links work."""
    return {"admin_nav": _verified(request)}


def _members(request, error=None):
    return render(request, "prototype/admin_members.html", {
        "active_page": "members", "error": error,
        "members": get_user_model().objects.order_by("email"),
    }, status=400 if error else 200)


@admin_only
@require_safe
def members(request):
    return _members(request)


@admin_only
@require_POST
def suspend(request, pk):
    member = get_object_or_404(get_user_model(), pk=pk)
    try:
        identity.suspend_user(member.email, actor=request.user)
    except (identity.SelfSuspensionError, identity.LastAdminError):
        return _members(request, "Kendinizi veya son etkin yöneticiyi askıya alamazsınız.")
    return redirect("admin_members")


@admin_only
@require_POST
def reactivate(request, pk):
    member = get_object_or_404(get_user_model(), pk=pk)
    identity.reactivate_user(member.email, actor=request.user)
    return redirect("admin_members")


@admin_only
@require_safe
def invitations(request):
    # DEC-032: list and revoke only; issuing stays with the operator until mail delivery exists.
    return render(request, "prototype/admin_invitations.html", {
        "active_page": "invitations", "invitations": identity.pending_invitations(),
    })


@admin_only
@require_POST
def revoke(request, pk):
    invitation = get_object_or_404(Invitation, pk=pk, used_at=None, revoked_at=None)
    identity.revoke_invitation(invitation.email, actor=request.user)
    return redirect("admin_invitations")


@admin_only
@require_safe
def health(request):
    return render(request, "prototype/admin_health.html", {"active_page": "health", **identity.health()})
