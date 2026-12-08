"""DEC-032 membership and health pages; no financial queries and no identity editing."""

from functools import wraps

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe

from .identity import services as identity
from .identity.models import Invitation


def admin_only(view):
    @login_required
    def authorized(request, *args, **kwargs):
        identity.require_admin(request.user)
        return view(request, *args, **kwargs)

    @never_cache
    @wraps(view)
    def gated(request, *args, **kwargs):
        # Checked before login so a closed surface answers everyone with the same 404.
        if not settings.ADMIN_SURFACE_ENABLED:
            raise Http404
        return authorized(request, *args, **kwargs)
    return gated


def navigation(request):
    """Context processor: the Admin nav appears only where its links work."""
    user = getattr(request, "user", None)
    return {"admin_nav": bool(settings.ADMIN_SURFACE_ENABLED and user and identity.is_admin(user))}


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
