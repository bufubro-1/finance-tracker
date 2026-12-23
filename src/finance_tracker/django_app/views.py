"""Invitation, recovery, onboarding and synthetic account pages; owner context comes from the session."""

from datetime import date
import re
from urllib.parse import urlencode
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import (
    INTERNAL_RESET_SESSION_TOKEN, LoginView, PasswordResetConfirmView, PasswordResetView,
)
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from finance_tracker.finance_rules import PROFILE_REVIEW_DAYS, previous_month

from .account_rules import (
    ACCOUNT_UNITS, DEFAULT_REPORTING_CURRENCY, PROTOTYPE_SCALE, SUPPORTED_CURRENCIES,
    format_minor, quantity_text,
)
from .exports import export_archive
from .financial_profile import (
    UNSUPPORTED_CURRENCY_MESSAGE, profile_summary, save_profile as save_profile_service,
)
from .forms import (
    AccountArchiveForm, AccountCreationForm, AccountRenameForm, GoalAccountsForm, GoalCloseForm, GoalForm,
    MoneyFlowForm, MoneyFlowUndoForm, OnboardingForm, PriceForm, ProfileForm,
    RecurringFlowForm, RecurringFlowStopForm, ReportScheduleForm,
)
from .goals import (
    close_goal as close_goal_service, create_goal as create_goal_service, goal_account_options, goal_list,
    set_goal_accounts as set_goal_accounts_service, update_goal as update_goal_service,
)
from .identity import services as identity
from .identity.forms import InvitationForm, NewPasswordForm, VerifiedPasswordResetForm
from .mfa_views import start_pending
from .models import Account, Goal, RecurringFlow, SavingsMovement, UserSettings
from .reports import generate_report, has_report, report_detail as report_detail_service, report_list
from .schedule import save_schedule as save_schedule_service, schedule_summary
from .services import (
    EXCESS_WITHDRAWAL_MESSAGE, CreationError, CurrencyLockedError, UpdateError,
    _amount_to_minor, _priceable_assets, _signed_minor, _supported_currency, account_detail_summary, account_history, account_recurring_flows,
    compare_snapshots, complete_onboarding, confirm_interval as confirm_interval_service,
    create_recurring_flow as create_recurring_flow_service,
    create_savings_account, mark_notification_read as mark_notification_read_service,
    mark_notifications_read as mark_notifications_read_service,
    notification_list, owner_today, prepare_read, price_list,
    record_money_flow as record_money_flow_service,
    record_price as record_price_service,
    recorded_accounts, refresh_prices as refresh_prices_service, rename_account as rename_account_service,
    require_owner, set_account_archived, set_reporting_currency, snapshot_history,
    stop_recurring_flow as stop_recurring_flow_service,
    undo_money_flow as undo_money_flow_service,
    update_recurring_flow as update_recurring_flow_service,
    utc_now, wealth_chart,
)

HUB_ACCOUNTS, HUB_GOALS = 5, 4  # the main screen shows the largest accounts and nearest goals and links to the rest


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
        # Another use of the link or a suspension may commit during the slow hash, so the update names the hash that
        # the token was checked with and the membership state. It writes no other column and needs no lock before it.
        checked = self.user.password
        user = form.save(commit=False)
        if not get_user_model().objects.filter(
            pk=user.pk, password=checked, is_active=True, email_verified=True,
        ).update(password=user.password):
            self.validlink = False
            return self.render_to_response(self.get_context_data())
        del self.request.session[INTERNAL_RESET_SESSION_TOKEN]
        identity.clear_throttle("login-email", user.email)
        return redirect(self.get_success_url())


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
    prepare_read(request.user, clock=utc_now)
    overview = recorded_accounts(request.user, clock=utc_now)
    cards = {card["id"]: card for card in overview["accounts"]}
    largest = sorted(overview["account_slices"], key=lambda item: item["minor"], reverse=True)[:HUB_ACCOUNTS]
    goals = goal_list(request.user, overview=overview)
    report_month, _ = previous_month(overview["today"])
    return render(request, "prototype/dashboard.html", {
        "active_page": "dashboard", "history": wealth_chart(request.user),
        "goals": goals, "nearest_goals": goals["active"][:HUB_GOALS], **overview,
        "has_suggestion": any(goal["progress"].get("status") == "plan" for goal in goals["active"][:HUB_GOALS]),
        "largest_accounts": [item | {"unit_balance": cards[item["id"]]["unit_balance"]} for item in largest],
        "unvalued_count": len(cards) - len(overview["account_slices"]),
        "needs_prices": any(not card["is_reporting"] for card in cards.values()),
        "report_month": report_month, "has_report": has_report(request.user, report_month),
    })


@never_cache
@require_safe
@login_required
def accounts(request):
    prepare_read(request.user, clock=utc_now)
    context = {"active_page": "accounts", **recorded_accounts(request.user, clock=utc_now)}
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
    recurring_error=None, recurring_reopen=False,
):
    summary = account_detail_summary(request.user, account.pk, clock=utc_now)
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
    recurring = account_recurring_flows(request.user, account.pk)
    show_notices = request.method == "GET"
    return render(request, "prototype/account_detail.html", {
        "active_page": "accounts",
        "account": summary,
        "is_archived": is_archived,
        "flow_form": flow_form,
        "rename_form": rename_form,
        "archive_form": archive_form,
        "history": history,
        "recurring_flows": recurring["flows"],
        "failed_occurrences": recurring["failed"],
        "reopen": reopen,
        "undo_error": undo_error,
        "undo_reopen": undo_reopen,
        "recurring_error": recurring_error,
        "recurring_reopen": recurring_reopen,
        "saved": show_notices and request.GET.get("saved") == "1",
        "added": show_notices and request.GET.get("added") == "1",
        "withdrawn": show_notices and request.GET.get("withdrawn") == "1",
        "undone": show_notices and request.GET.get("undone") == "1",
        "renamed": show_notices and request.GET.get("renamed") == "1",
        "archived_notice": show_notices and request.GET.get("archived") == "1" and is_archived,
        "unarchived": show_notices and request.GET.get("unarchived") == "1" and not is_archived,
        "flow_saved": show_notices and request.GET.get("flow_saved") == "1",
        "flow_updated": show_notices and request.GET.get("flow_updated") == "1",
        "flow_stopped": show_notices and request.GET.get("flow_stopped") == "1",
    })


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def account_detail(request, pk):
    require_owner(request.user)
    account = get_object_or_404(Account, pk=pk, owner=request.user)
    if request.method == "GET":
        prepare_read(request.user, clock=utc_now)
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


def _initial_flow_amount(unit, amount):
    if unit == "gold":
        return quantity_text(amount)
    return format_minor(_amount_to_minor(amount, PROTOTYPE_SCALE)).replace(",", "")


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def create_recurring_flow(request, pk):
    require_owner(request.user)
    account = get_object_or_404(Account, pk=pk, owner=request.user)
    preferences = UserSettings.objects.filter(owner=request.user).first()
    today = owner_today(preferences, utc_now())
    if request.method == "GET":
        form = RecurringFlowForm(
            unit=account.unit, mode="create",
            initial={"start_date": today, "submission_key": uuid4()},
        )
    else:
        form = RecurringFlowForm(request.POST, unit=account.unit, mode="create")
        if form.is_valid():
            weekday, month_day = form.parsed_schedule()
            try:
                create_recurring_flow_service(
                    request.user,
                    account_id=account.pk,
                    name=form.cleaned_data["name"],
                    direction=form.cleaned_data["direction"],
                    amount=form.cleaned_data["amount"],
                    weekday=weekday,
                    month_day=month_day,
                    start_date=form.cleaned_data["start_date"],
                    submission_key=form.cleaned_data["submission_key"],
                )
            except UpdateError as error:
                if error.code == "not_found":
                    raise Http404
                form.add_error(None, str(error))
            else:
                return redirect(f"{reverse('account_detail', args=[account.pk])}?flow_saved=1")
    return render(request, "prototype/recurring_flow_form.html", {
        "active_page": "accounts",
        "account": account,
        "unit_label": ACCOUNT_UNITS[account.unit],
        "form": form,
        "mode": "create",
        "heading": "Tekrarlayan akış ekle",
        "submit_label": "Akışı kaydet",
        "action_url": reverse("create_recurring_flow", args=[account.pk]),
        "reopen": False,
        "reopen_url": reverse("create_recurring_flow", args=[account.pk]),
        "is_archived": account.archived_at is not None,
    })


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def edit_recurring_flow(request, pk, flow_pk):
    require_owner(request.user)
    account = get_object_or_404(Account, pk=pk, owner=request.user)
    flow = get_object_or_404(RecurringFlow, pk=flow_pk, owner=request.user, account=account)
    reopen = False
    if request.method == "GET":
        schedule_value = f"w{flow.weekday}" if flow.weekday is not None else f"m{flow.month_day}"
        form = RecurringFlowForm(
            unit=account.unit, mode="edit",
            initial={
                "name": flow.name,
                "direction": flow.direction,
                "amount": _initial_flow_amount(account.unit, flow.amount),
                "schedule": schedule_value,
                "start_date": flow.start_date,
                "expected_version": flow.version,
            },
        )
    else:
        form = RecurringFlowForm(request.POST, unit=account.unit, mode="edit")
        if form.is_valid():
            weekday, month_day = form.parsed_schedule()
            try:
                update_recurring_flow_service(
                    request.user,
                    flow_id=flow.pk,
                    expected_version=form.cleaned_data["expected_version"],
                    name=form.cleaned_data["name"],
                    direction=form.cleaned_data["direction"],
                    amount=form.cleaned_data["amount"],
                    weekday=weekday,
                    month_day=month_day,
                    start_date=form.cleaned_data["start_date"],
                )
            except UpdateError as error:
                if error.code == "not_found":
                    raise Http404
                form.add_error(None, str(error))
                reopen = error.code == "stale"
            else:
                return redirect(f"{reverse('account_detail', args=[account.pk])}?flow_updated=1")
    return render(request, "prototype/recurring_flow_form.html", {
        "active_page": "accounts",
        "account": account,
        "flow": flow,
        "unit_label": ACCOUNT_UNITS[account.unit],
        "form": form,
        "mode": "edit",
        "heading": "Tekrarlayan akışı düzenle",
        "submit_label": "Değişiklikleri kaydet",
        "action_url": reverse("edit_recurring_flow", args=[account.pk, flow.pk]),
        "reopen": reopen,
        "reopen_url": reverse("edit_recurring_flow", args=[account.pk, flow.pk]),
        "is_archived": account.archived_at is not None,
    })


@never_cache
@login_required
@require_POST
def stop_recurring_flow(request, pk, flow_pk):
    require_owner(request.user)
    account = get_object_or_404(Account, pk=pk, owner=request.user)
    flow = get_object_or_404(RecurringFlow, pk=flow_pk, owner=request.user, account=account)
    form = RecurringFlowStopForm(request.POST)
    if not form.is_valid():
        return _render_account_page(request, account, recurring_error="Tekrarlayan akış bilgileri geçersiz.")
    try:
        stop_recurring_flow_service(
            request.user,
            flow_id=flow.pk,
            expected_version=form.cleaned_data["expected_version"],
        )
    except UpdateError as error:
        if error.code == "not_found":
            raise Http404
        return _render_account_page(
            request, account,
            recurring_error=str(error),
            recurring_reopen=(error.code == "stale"),
        )
    return redirect(f"{reverse('account_detail', args=[account.pk])}?flow_stopped=1")


def _notifications_redirect(request, *, busy=False):
    target = reverse("notifications")
    params = []
    raw_page = request.POST.get("page", "")
    if raw_page.isascii() and raw_page.isdigit() and len(raw_page) <= 9:
        page = int(raw_page)
        if page > 1:
            params.append(f"page={page}")
    if busy:
        params.append("busy=1")
    return redirect(f"{target}?{'&'.join(params)}" if params else target)


@never_cache
@require_safe
@login_required
def notifications(request):
    require_owner(request.user)
    data = notification_list(request.user, page=request.GET.get("page", 1))
    return render(request, "prototype/notifications.html", {
        "active_page": "notifications",
        "busy": request.GET.get("busy") == "1",
        **data,
    })


@never_cache
@login_required
@require_POST
def mark_notifications_read(request):
    require_owner(request.user)
    raw = request.POST.get("up_to_id", "")
    busy = False
    if raw.isascii() and raw.isdigit() and len(raw) <= 18:
        try:
            mark_notifications_read_service(request.user, up_to_id=int(raw))
        except UpdateError as error:
            if error.code == "busy":
                busy = True
    return _notifications_redirect(request, busy=busy)


@never_cache
@login_required
@require_POST
def mark_notification_read(request, pk):
    require_owner(request.user)
    busy = False
    try:
        mark_notification_read_service(request.user, pk)
    except UpdateError as error:
        if error.code == "not_found":
            raise Http404
        if error.code == "busy":
            busy = True
    return _notifications_redirect(request, busy=busy)


PRICE_REFRESH_TEXTS = {
    "saved": "Fiyatlar güncellendi.",
    "current": "Fiyatlar zaten güncel.",
    "recent": "Fiyatlar az önce kontrol edildi.",
    "failed": "Fiyatların tamamı alınamadı; kayıtlı fiyatlar gösteriliyor.",
}


def _render_prices_page(
    request, *, bound_asset_id=None, bound_form=None, reopen_asset_id=None,
):
    data = price_list(request.user, clock=utc_now)
    currency = data["currency"]
    today = data["today"]
    saved_raw = request.GET.get("saved", "") if request.method == "GET" else ""
    cards = []
    for item in data["prices"]:
        asset_id = item["asset_id"]
        if bound_asset_id == asset_id and bound_form is not None:
            form = bound_form
        else:
            form = PriceForm(
                currency=currency,
                max_date=today,
                auto_id=f"id_asset_{asset_id}_%s",
                initial={
                    "effective_date": today,
                    "expected_latest_id": item["latest_id"],
                    "submission_key": uuid4(),
                },
            )
        cards.append({
            **item,
            "form": form,
            "saved": saved_raw == str(asset_id),
            "reopen": reopen_asset_id == asset_id,
        })
    refresh_result = request.GET.get("refresh") if request.method == "GET" else None
    refresh_text = PRICE_REFRESH_TEXTS.get(refresh_result)
    if data["round_unfinished"] and refresh_result != "failed":
        # The stored state decides: the address may be old or typed by hand.
        refresh_text = "Son fiyat kontrolü tamamlanmadı; kayıtlı fiyatlar gösteriliyor."
    return render(request, "prototype/prices.html", {
        "active_page": "prices",
        "cards": cards,
        "currency": currency,
        "today": today,
        "show_refresh": bool(settings.PRICE_PROVIDER) and data["fetchable"],
        "checked_local": data["checked_local"],
        "succeeded_local": data["succeeded_local"],
        "round_unfinished": data["round_unfinished"],
        "refresh_text": refresh_text,
        "refresh_result": refresh_result,
    })


@never_cache
@require_safe
@login_required
def prices(request):
    prepare_read(request.user, clock=utc_now)
    return _render_prices_page(request)


@never_cache
@login_required
@require_POST
def refresh_prices(request):
    result = refresh_prices_service(request.user, force=True, clock=utc_now)
    return redirect(reverse("prices") + (f"?refresh={result}" if result else ""))


@never_cache
@login_required
@require_POST
def record_price(request, asset_pk):
    require_owner(request.user)
    preferences = UserSettings.objects.filter(owner=request.user).first()
    currency = (
        preferences.reporting_currency
        if preferences and preferences.reporting_currency in SUPPORTED_CURRENCIES
        and preferences.minor_unit_scale == PROTOTYPE_SCALE
        else None
    )
    asset = get_object_or_404(_priceable_assets(request.user, currency), pk=asset_pk)
    today = owner_today(preferences, utc_now())
    form = PriceForm(
        request.POST,
        currency=currency,
        max_date=today,
        auto_id=f"id_asset_{asset.pk}_%s",
    )
    reopen_asset_id = None
    if form.is_valid():
        try:
            record_price_service(
                request.user,
                asset_id=asset.pk,
                expected_latest_id=form.cleaned_data["expected_latest_id"],
                unit_price=form.cleaned_data["unit_price"],
                effective_date=form.cleaned_data["effective_date"],
                submission_key=form.cleaned_data["submission_key"],
                clock=utc_now,
            )
        except UpdateError as error:
            if error.code == "not_found":
                raise Http404
            form.add_error(None, str(error))
            if error.code == "stale":
                reopen_asset_id = asset.pk
        else:
            return redirect(f"{reverse('prices')}?saved={asset.pk}#fiyat-{asset.pk}")
    return _render_prices_page(
        request,
        bound_asset_id=asset.pk,
        bound_form=form,
        reopen_asset_id=reopen_asset_id,
    )


def _posted_date(value):
    """ISO date text of the comparison form; None for anything else."""
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def _render_history(request, *, start_text, end_text, error=None):
    points = snapshot_history(request.user, page=request.GET.get("page", 1))
    if points["last_two"] and not (start_text or end_text):
        start_text, end_text = (day.isoformat() for day in points["last_two"])
    comparison = None
    if points["last_two"] or start_text or end_text:
        try:
            comparison = compare_snapshots(
                request.user, start=_posted_date(start_text), end=_posted_date(end_text), clock=utc_now,
            )
        except UpdateError as refused:
            error = error or str(refused)
    return render(request, "prototype/history.html", {
        "active_page": "history", "history": wealth_chart(request.user), "points": points,
        "comparison": comparison, "start_text": start_text, "end_text": end_text, "error": error,
        "confirmed_notice": request.method == "GET" and request.GET.get("onay") == "1"
        and comparison is not None and comparison["confirmed"],
    })


@never_cache
@require_safe
@login_required
def history(request):
    prepare_read(request.user, clock=utc_now)
    return _render_history(
        request, start_text=request.GET.get("baslangic", ""), end_text=request.GET.get("bitis", ""),
    )


@never_cache
@login_required
@require_POST
def confirm_interval(request):
    require_owner(request.user)
    start_text, end_text = request.POST.get("baslangic", ""), request.POST.get("bitis", "")
    try:
        confirm_interval_service(
            request.user, start=_posted_date(start_text), end=_posted_date(end_text),
            expected_digest=request.POST.get("digest", ""), clock=utc_now,
        )
    except UpdateError as error:
        # No prepare_read here: the owner first sees the figures that belong to the message.
        return _render_history(request, start_text=start_text, end_text=end_text, error=str(error))
    query = urlencode({"baslangic": start_text, "bitis": end_text, "onay": 1})
    return redirect(f"{reverse('history')}?{query}#karsilastirma")


def _render_reports(request, *, error=None, schedule_form=None, reopen=False, status=200):
    # No prepare_read, here and on the report: neither page shows a current balance or price.
    schedule = schedule_summary(request.user, clock=utc_now)
    return render(request, "prototype/reports.html", {
        "active_page": "reports", "error": error, **report_list(request.user, clock=utc_now),
        "schedule": schedule,
        "schedule_form": schedule_form or ReportScheduleForm(
            initial=schedule | {"expected_version": schedule["version"]}),
        "reopen": reopen,
        "saved": request.method == "GET" and request.GET.get("saved") == "1",
    }, status=status)


@never_cache
@require_safe
@login_required
def reports(request):
    return _render_reports(request)


@never_cache
@login_required
@require_POST
def create_report(request):
    require_owner(request.user)
    shown_id = request.POST.get("expected_latest_id", "")
    try:
        result = generate_report(
            request.user, period_start=_posted_date(request.POST.get("period_start", "")),
            expected_latest_id=int(shown_id) if re.fullmatch(r"[0-9]{1,19}", shown_id) else None, clock=utc_now,
        )
    except UpdateError as error:
        return _render_reports(request, error=str(error), status=503 if error.code == "busy" else 200)
    return redirect(f"{reverse('report_detail', args=[result.report.pk])}?{'created' if result.created else 'existing'}=1")


@never_cache
@login_required
@require_POST
def save_report_schedule(request):
    require_owner(request.user)
    form = ReportScheduleForm(request.POST)
    code = None
    if form.is_valid():
        try:
            save_schedule_service(request.user, **form.cleaned_data, clock=utc_now)
        except UpdateError as error:
            form.add_error(None, str(error))
            code = error.code
        else:
            return redirect(f"{reverse('reports')}?saved=1")
    return _render_reports(request, schedule_form=form, reopen=code == "stale", status=503 if code == "busy" else 200)


@never_cache
@require_safe
@login_required
def report_detail(request, pk):
    try:
        detail = report_detail_service(request.user, pk)
    except UpdateError:
        raise Http404 from None
    return render(request, "prototype/report_detail.html", {
        "active_page": "reports", **detail,
        "created": request.GET.get("created") == "1", "existing": request.GET.get("existing") == "1",
    })


@never_cache
@require_safe
@login_required
def goals(request):
    prepare_read(request.user, clock=utc_now)
    overview = recorded_accounts(request.user, clock=utc_now)
    listed = goal_list(request.user, overview=overview)
    return render(request, "prototype/goals.html", {
        "active_page": "goals",
        "currency": overview["currency"],
        "has_accounts": overview["accounts"] or overview["archived"],
        "goals": listed,
        "reached_count": sum(goal["progress"].get("status") == "funded" for goal in listed["active"]),
        "created": request.GET.get("created") == "1",
        "closed": request.GET.get("closed") == "1",
    })


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def create_goal(request):
    require_owner(request.user)
    if request.method == "GET":
        prepare_read(request.user, clock=utc_now)
    if not Account.objects.filter(owner=request.user).exists():
        return redirect("goals")  # that page asks for an account first
    form = GoalForm(
        request.POST if request.method == "POST" else None,
        currency=_supported_currency(UserSettings.objects.filter(owner=request.user).first()),
        initial={"submission_key": uuid4()},
    )
    if form.is_valid():
        try:
            create_goal_service(request.user, **form.cleaned_data)
        except UpdateError as error:
            form.add_error(None, str(error))
        else:
            return redirect(f"{reverse('goals')}?created=1")
    return render(request, "prototype/goal_form.html", {"active_page": "goals", "form": form})


def _render_goal_page(request, goal, *, form=None, accounts_error=None, close_error=None, reopen=False):
    overview = recorded_accounts(request.user, clock=utc_now)
    listed = goal_list(request.user, overview=overview)
    item = next(row for row in listed["active"] + listed["closed"] if row["id"] == goal.pk)
    if form is None:
        form = GoalForm(currency=overview["currency"], mode="edit", initial={
            "name": item["name"], "target": item["target"].replace(",", ""),
            "target_date": item["target_date"], "expected_version": item["version"],
        })
    options = goal_account_options(listed, goal.pk, overview)
    accounts_version = item["version"]
    if accounts_error:  # the ticks and the version of the refused form stay together
        ticked, accounts_version = request.POST.getlist("accounts"), request.POST.get("expected_version", "")
        for option in options:
            option["linked"] = str(option["id"]) in ticked
    return render(request, "prototype/goal_detail.html", {
        "active_page": "goals",
        "currency": overview["currency"],
        "goal": item,
        "form": form,
        "account_options": options,
        "accounts_version": accounts_version,
        "accounts_error": accounts_error,
        "close_error": close_error,
        "reopen": reopen,
        "saved": request.method == "GET" and request.GET.get("saved") == "1",
    })


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def goal_detail(request, pk):
    require_owner(request.user)
    goal = get_object_or_404(Goal, pk=pk, owner=request.user)
    if request.method == "GET":
        prepare_read(request.user, clock=utc_now)
        return _render_goal_page(request, goal)
    form = GoalForm(
        request.POST, mode="edit",
        currency=_supported_currency(UserSettings.objects.filter(owner=request.user).first()),
    )
    reopen = False
    if form.is_valid():
        try:
            update_goal_service(request.user, goal_id=goal.pk, **form.cleaned_data)
        except UpdateError as error:
            form.add_error(None, str(error))
            reopen = error.code == "stale"
        else:
            return redirect(f"{reverse('goal_detail', args=[goal.pk])}?saved=1")
    return _render_goal_page(request, goal, form=form, reopen=reopen)


@never_cache
@login_required
@require_POST
def set_goal_accounts(request, pk):
    require_owner(request.user)
    goal = get_object_or_404(Goal, pk=pk, owner=request.user)
    form = GoalAccountsForm(
        request.POST, account_ids=Account.objects.filter(owner=request.user).values_list("pk", flat=True),
    )
    if not form.is_valid():
        error = form.errors.get("accounts", ["Hedef bilgileri geçersiz."])[0]
        return _render_goal_page(request, goal, accounts_error=error)
    try:
        set_goal_accounts_service(
            request.user, goal_id=goal.pk, expected_version=form.cleaned_data["expected_version"],
            account_ids=form.cleaned_data["accounts"],
        )
    except UpdateError as error:
        return _render_goal_page(request, goal, accounts_error=str(error), reopen=error.code == "stale")
    return redirect(f"{reverse('goal_detail', args=[goal.pk])}?saved=1")


@never_cache
@login_required
@require_POST
def close_goal(request, pk):
    require_owner(request.user)
    goal = get_object_or_404(Goal, pk=pk, owner=request.user)
    form = GoalCloseForm(request.POST)
    if not form.is_valid():
        return _render_goal_page(request, goal, close_error="Hedef bilgileri geçersiz.")
    try:
        close_goal_service(request.user, goal_id=goal.pk, expected_version=form.cleaned_data["expected_version"])
    except UpdateError as error:
        return _render_goal_page(request, goal, close_error=str(error), reopen=error.code == "stale")
    return redirect(f"{reverse('goals')}?closed=1")


def _render_profile(request, *, form=None, reopen=False, export_error=None):
    preferences = UserSettings.objects.filter(owner=request.user).first()
    currency = _supported_currency(preferences)
    # No prepare_read: the page shows no balance, price or history.
    summary = profile_summary(request.user, today=owner_today(preferences, utc_now())) or {}
    income, expenses, surplus = (summary.get(name) for name in ("income_minor", "expenses_minor", "surplus_minor"))
    income, expenses = (None if minor is None else format_minor(minor) for minor in (income, expenses))
    return render(request, "prototype/profile.html", {
        "active_page": "profile",
        "currency": currency,
        "has_accounts": Account.objects.filter(owner=request.user).exists(),
        "profile": summary,
        "income": income,
        "expenses": expenses,
        "surplus": None if surplus is None else _signed_minor(surplus),
        "review_days": PROFILE_REVIEW_DAYS,
        "form": form or ProfileForm(currency=currency, initial={
            "income": (income or "").replace(",", ""), "expenses": (expenses or "").replace(",", ""),
            "expected_version": summary.get("version", 0),
        }),
        "refused": UNSUPPORTED_CURRENCY_MESSAGE if request.method == "POST" and currency is None else None,
        "reopen": reopen,
        "saved": request.method == "GET" and request.GET.get("saved") == "1",
        "export_error": export_error,
    }, status=503 if export_error else 200)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def profile(request):
    require_owner(request.user)
    if request.method == "GET":
        return _render_profile(request)
    form = ProfileForm(
        request.POST, currency=_supported_currency(UserSettings.objects.filter(owner=request.user).first()),
    )
    reopen = False
    if form.is_valid():
        try:
            save_profile_service(request.user, **form.cleaned_data)
        except UpdateError as error:
            form.add_error(None, str(error))
            reopen = error.code == "stale"
        else:
            return redirect(f"{reverse('profile')}?saved=1")
    return _render_profile(request, form=form, reopen=reopen)


@never_cache
@require_safe
@login_required
def export_data(request):
    require_owner(request.user)
    instant = utc_now()
    try:
        content = export_archive(request.user, clock=lambda: instant)
    except UpdateError as error:
        if error.code != "busy":
            raise
        return _render_profile(request, export_error=str(error))
    day = owner_today(UserSettings.objects.filter(owner=request.user).first(), instant)
    return HttpResponse(content, content_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="finance-tracker-{day.isoformat()}.zip"',
    })
