"""Invitation, recovery and synthetic account pages; owner context comes from the session."""

from uuid import uuid4

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordResetConfirmView, PasswordResetView
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_safe

from .forms import AccountCreationForm, AccountUpdateForm
from .identity import services as identity
from .identity.forms import InvitationForm, NewPasswordForm, VerifiedPasswordResetForm
from .mfa_views import start_pending
from .models import Account, UserSettings
from .services import (
    CreationError, UpdateError, create_savings_account, record_account_update, recorded_accounts,
    require_owner, utc_now,
)


@never_cache
def csrf_failure(request, reason=""):
    # Do not reflect the middleware reason or submitted values into the response.
    return render(request, "prototype/csrf_error.html", status=403)


class RoleLoginView(LoginView):
    def form_valid(self, form):
        user = form.get_user()
        if user.is_staff:  # DEC-034: a password alone never signs an Admin in.
            start_pending(self.request, user)
            return redirect("mfa_verify")
        response = super().form_valid(form)
        # DEC-036: User only; Admin returned above. None resets a session remembered by an earlier sign-in.
        self.request.session.set_expiry(settings.REMEMBER_SESSION_AGE if form.cleaned_data.get("remember") else None)
        return response


@sensitive_post_parameters("new_password1", "new_password2")
@never_cache
@require_http_methods(["GET", "POST"])
def accept_invitation(request, token):
    # GET renders for any token, so a URL cannot be probed for validity.
    form = InvitationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            identity.accept_invitation(token, form.cleaned_data["email"], form.cleaned_data["new_password1"])
        except identity.InvitationError:
            form.add_error(None, identity.INVALID_INVITATION)
        else:
            return redirect("login")
    return render(request, "prototype/auth_form.html", {
        "form": form, "heading": "Daveti kabul et", "submit": "Hesabı oluştur",
        "intro": "Davet edilen e-posta adresinizi girin ve bir şifre belirleyin.",
    })


class ThrottledPasswordResetView(PasswordResetView):
    form_class = VerifiedPasswordResetForm
    template_name = "prototype/auth_form.html"
    email_template_name = "prototype/password_reset_email.html"
    subject_template_name = "prototype/password_reset_subject.html"
    extra_context = {
        "heading": "Şifremi unuttum", "submit": "Sıfırlama bağlantısı iste",
        "intro": "Hesabınızın e-posta adresini girin.",
    }

    def form_valid(self, form):
        email = identity.normalize_email(form.cleaned_data["email"])
        if not (identity.throttle_allows("reset-ip", self.request.META.get("REMOTE_ADDR", ""))
                and identity.throttle_allows("reset-email", email)):
            return redirect(self.get_success_url())  # Same response, no mail.
        return super().form_valid(form)


class VerifiedPasswordResetConfirmView(PasswordResetConfirmView):
    form_class = NewPasswordForm
    template_name = "prototype/auth_form.html"
    extra_context = {"heading": "Yeni şifre belirle", "submit": "Şifreyi değiştir"}

    def get_user(self, uidb64):
        # Django's reset token ignores is_active, so a suspended user's link is refused here.
        user = super().get_user(uidb64)
        return user if user and user.is_active and user.email_verified else None

    def form_valid(self, form):
        response = super().form_valid(form)
        identity.clear_throttle("login-email", self.user.email)
        return response


@never_cache
@require_safe
@login_required
def dashboard(request):
    return render(request, "prototype/dashboard.html", {
        "active_page": "dashboard", **recorded_accounts(request.user),
    })


@never_cache
@require_safe
@login_required
def accounts(request):
    context = {"active_page": "accounts", **recorded_accounts(request.user)}
    # Only acknowledge a saved object owned by this session; never echo query-string names.
    for flag in ("saved", "updated"):
        context[flag] = any(str(card["id"]) == request.GET.get(flag) for card in context["accounts"])
    return render(request, "prototype/accounts.html", context)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def create_account(request):
    require_owner(request.user)
    form = AccountCreationForm(
        request.POST if request.method == "POST" else None,
        initial={"submission_key": uuid4()},
    )
    if request.method == "POST" and form.is_valid():
        try:
            result = create_savings_account(request.user, **form.cleaned_data)
        except CreationError as error:
            form.add_error(error.field, str(error))
        else:
            return redirect(f"{reverse('accounts')}?saved={result.account.pk}")
    return render(request, "prototype/account_form.html", {"active_page": "create", "form": form})


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def update_account(request, pk):
    require_owner(request.user)
    account = get_object_or_404(Account, pk=pk, owner=request.user)
    today = utc_now().date()
    form = AccountUpdateForm(
        request.POST if request.method == "POST" else None,
        currency=UserSettings.objects.get(owner=request.user).reporting_currency, today=today,
        initial={"effective_date": today, "expected_version": account.version, "submission_key": uuid4()},
    )
    reopen = False  # a stale or reused form cannot succeed again; only a fresh GET gets a new version and key
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            record_account_update(
                request.user, account_id=account.pk, expected_version=data["expected_version"],
                effective_date=data["effective_date"], submission_key=data["submission_key"],
                amount=data["cash"], reason=data["reason"], holdings=data["holdings"],
            )
        except UpdateError as error:
            form.add_error(None, str(error))
            reopen = error.code in ("stale", "key_conflict")
        else:
            return redirect(f"{reverse('accounts')}?updated={account.pk}")
    card = next(c for c in recorded_accounts(request.user)["accounts"] if c["id"] == account.pk)
    return render(request, "prototype/account_update.html", {
        "active_page": "accounts", "form": form, "account": card, "reopen": reopen,
    })
