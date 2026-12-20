"""Invitation, recovery, onboarding and synthetic account pages; owner context comes from the session."""

from uuid import uuid4

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordResetConfirmView, PasswordResetView
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .account_rules import ACCOUNT_UNITS, DEFAULT_REPORTING_CURRENCY, SUPPORTED_CURRENCIES
from .forms import (
    AccountArchiveForm, AccountCreationForm, AccountRenameForm,
    MoneyFlowForm, MoneyFlowUndoForm, OnboardingForm,
)
from .identity import services as identity
from .identity.forms import InvitationForm, NewPasswordForm, VerifiedPasswordResetForm
from .mfa_views import start_pending
from .models import Account, SavingsMovement, UserSettings
from .services import (
    EXCESS_WITHDRAWAL_MESSAGE, CreationError, CurrencyLockedError, UpdateError,
    account_detail_summary, account_history, complete_onboarding,
    create_savings_account, record_money_flow as record_money_flow_service,
    recorded_accounts, rename_account as rename_account_service,
    require_owner, set_account_archived, set_reporting_currency,
    undo_money_flow as undo_money_flow_service,
)


@never_cache
def csrf_failure(request, reason=""):
    # Do not reflect the middleware reason or submitted values into the response.
    return render(request, "prototype/csrf_error.html", status=403)


class RoleLoginView(LoginView):
    def get_default_redirect_url(self):
        user = self.request.user
        if (user.is_authenticated and not user.is_staff and not user.is_superuser
                and not UserSettings.objects.filter(owner=user).exists()):
            return reverse("onboarding")
        return super().get_default_redirect_url()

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
@login_required
@require_http_methods(["GET", "POST"])
def onboarding(request):
    require_owner(request.user)
    has_accounts = Account.objects.filter(owner=request.user).exists()
    if request.method == "GET":
        if has_accounts:
            return redirect("dashboard")
        preferences = UserSettings.objects.filter(owner=request.user).first()
        initial_currency = (
            preferences.reporting_currency
            if preferences and preferences.reporting_currency in SUPPORTED_CURRENCIES
            else DEFAULT_REPORTING_CURRENCY
        )
        form = OnboardingForm(initial={
            "reporting_currency": initial_currency,
            "submission_key": uuid4(),
        })
        return render(request, "prototype/onboarding.html", {"active_page": "onboarding", "form": form})
    if request.POST.get("action") == "skip":
        if not has_accounts:
            try:
                set_reporting_currency(request.user, DEFAULT_REPORTING_CURRENCY)
            except CurrencyLockedError:
                pass
        return redirect("dashboard")
    form = OnboardingForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        amounts = {unit: data[f"amount_{unit}"] for unit in ACCOUNT_UNITS}
        try:
            complete_onboarding(
                request.user,
                reporting_currency=data["reporting_currency"],
                amounts=amounts,
                submission_key=data["submission_key"],
            )
        except CreationError as error:
            form.add_error(error.field, str(error))
        else:
            return redirect("dashboard")
    return render(request, "prototype/onboarding.html", {"active_page": "onboarding", "form": form})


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
    active_ids = {str(card["id"]) for card in context["accounts"]}
    archived_ids = {str(item["id"]) for item in context["archived"]}
    for flag in ("saved", "renamed", "unarchived"):
        context[flag] = request.GET.get(flag) in active_ids
    context["archived_notice"] = request.GET.get("archived") in archived_ids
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
            return redirect(f"{reverse('account_detail', args=[result.account.pk])}?saved=1")
    return render(request, "prototype/account_form.html", {"active_page": "create", "form": form})


def _render_account_page(
    request, account, *, flow_form=None, rename_form=None, archive_form=None,
    reopen=False, undo_error=None, undo_reopen=False,
):
    summary = account_detail_summary(request.user, account.pk)
    is_archived = summary["is_archived"]
    if not is_archived:
        if flow_form is None and summary["value_known"]:
            flow_form = MoneyFlowForm(
                unit=summary["unit"],
                initial={"expected_version": summary["version"], "submission_key": uuid4()},
            )
        if rename_form is None:
            rename_form = AccountRenameForm(
                initial={"name": summary["name"], "expected_version": summary["version"]},
            )
    if archive_form is None:
        archive_form = AccountArchiveForm(initial={
            "archived": "0" if is_archived else "1",
            "expected_version": summary["version"],
        })
    history = account_history(request.user, account.pk)
    for row in history:
        if row["can_undo"]:
            row["undo_key"] = uuid4()
    show_notices = request.method == "GET"
    return render(request, "prototype/account_detail.html", {
        "active_page": "accounts",
        "account": summary,
        "is_archived": is_archived,
        "flow_form": flow_form,
        "rename_form": rename_form,
        "archive_form": archive_form,
        "history": history,
        "reopen": reopen,
        "undo_error": undo_error,
        "undo_reopen": undo_reopen,
        "saved": show_notices and request.GET.get("saved") == "1",
        "added": show_notices and request.GET.get("added") == "1",
        "withdrawn": show_notices and request.GET.get("withdrawn") == "1",
        "undone": show_notices and request.GET.get("undone") == "1",
        "renamed": show_notices and request.GET.get("renamed") == "1",
        "archived_notice": show_notices and request.GET.get("archived") == "1" and is_archived,
        "unarchived": show_notices and request.GET.get("unarchived") == "1" and not is_archived,
    })


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def account_detail(request, pk):
    require_owner(request.user)
    account = get_object_or_404(Account, pk=pk, owner=request.user)
    if request.method == "GET":
        return _render_account_page(request, account)
    form = MoneyFlowForm(request.POST, unit=account.unit)
    reopen = False
    if form.is_valid():
        direction = form.cleaned_data["direction"]
        try:
            record_money_flow_service(
                request.user,
                account_id=account.pk,
                expected_version=form.cleaned_data["expected_version"],
                direction=direction,
                amount=form.cleaned_data["amount"],
                submission_key=form.cleaned_data["submission_key"],
            )
        except UpdateError as error:
            if error.code == "not_found":
                raise Http404
            field = "amount" if str(error) == EXCESS_WITHDRAWAL_MESSAGE else None
            form.add_error(field, str(error))
            reopen = error.code == "stale"
        else:
            flag = "added" if direction == "add" else "withdrawn"
            return redirect(f"{reverse('account_detail', args=[account.pk])}?{flag}=1")
    return _render_account_page(request, account, flow_form=form, reopen=reopen)


@never_cache
@login_required
@require_POST
def undo_money_flow(request, pk):
    require_owner(request.user)
    account = get_object_or_404(Account, pk=pk, owner=request.user)
    form = MoneyFlowUndoForm(request.POST)
    if not form.is_valid():
        return _render_account_page(request, account, undo_error="Geri alma bilgileri geçersiz.")
    movement = get_object_or_404(
        SavingsMovement, pk=form.cleaned_data["movement_id"], owner=request.user, account=account,
    )
    try:
        undo_money_flow_service(
            request.user,
            movement_id=movement.pk,
            expected_version=form.cleaned_data["expected_version"],
            submission_key=form.cleaned_data["submission_key"],
        )
    except UpdateError as error:
        if error.code == "not_found":
            raise Http404
        return _render_account_page(
            request, account, undo_error=str(error), undo_reopen=(error.code == "stale"),
        )
    return redirect(f"{reverse('account_detail', args=[account.pk])}?undone=1")


@never_cache
@login_required
@require_POST
def rename_account(request, pk):
    require_owner(request.user)
    account = get_object_or_404(Account, pk=pk, owner=request.user)
    form = AccountRenameForm(request.POST)
    reopen = False
    if form.is_valid():
        try:
            rename_account_service(
                request.user, account_id=account.pk,
                expected_version=form.cleaned_data["expected_version"],
                name=form.cleaned_data["name"],
            )
        except UpdateError as error:
            field = "name" if error.code in ("duplicate", "invalid") else None
            form.add_error(field, str(error))
            reopen = error.code == "stale"
        else:
            return redirect(f"{reverse('account_detail', args=[account.pk])}?renamed=1")
    return _render_account_page(request, account, rename_form=form, reopen=reopen)


@never_cache
@login_required
@require_POST
def archive_account(request, pk):
    require_owner(request.user)
    account = get_object_or_404(Account, pk=pk, owner=request.user)
    form = AccountArchiveForm(request.POST)
    reopen = False
    if form.is_valid():
        archived = form.cleaned_data["archived"]
        try:
            set_account_archived(
                request.user, account_id=account.pk,
                expected_version=form.cleaned_data["expected_version"],
                archived=archived,
            )
        except UpdateError as error:
            form.add_error(None, str(error))
            reopen = error.code == "stale"
        else:
            flag = "archived" if archived else "unarchived"
            return redirect(f"{reverse('account_detail', args=[account.pk])}?{flag}=1")
    return _render_account_page(request, account, archive_form=form, reopen=reopen)
