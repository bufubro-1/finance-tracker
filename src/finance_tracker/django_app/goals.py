"""Owner-scoped savings goals; a goal adds no wealth and locks no money (FR-016, BR-020)."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db import IntegrityError, OperationalError, transaction

from .account_rules import clean_goal_name, format_minor
from .models import Account, Goal, UserSettings
from .services import (
    UpdateError, _aware_utc, _busy_or_raise, _fingerprint, _parse_flow_amount, _supported_currency,
    require_owner, utc_now,
)

NO_ACCOUNT_MESSAGE = "Önce bir hesap oluşturun."
STALE_GOAL_MESSAGE = "Hedef başka bir güncellemeyle değişti. Formu aşağıdaki bağlantıyla yeniden açıp tekrar deneyin."


@dataclass(frozen=True)
class GoalResult:
    goal: Goal
    created: bool


def _clean_goal(owner, name, target, target_date):
    """Name and target in minor units of the reporting currency."""
    try:
        name = clean_goal_name(name)
    except ValueError as error:
        raise UpdateError(str(error)) from None
    if type(target_date) is not date:
        raise UpdateError("Geçerli bir son tarih girin.")
    # The first account locks the currency for good, so it is read only after an account is seen (DEC-053).
    if not Account.objects.filter(owner=owner).exists():
        raise UpdateError(NO_ACCOUNT_MESSAGE)
    currency = _supported_currency(UserSettings.objects.filter(owner=owner).first())
    if currency is None:
        raise UpdateError("Mevcut para birimi ayarları desteklenmiyor. Hedef kaydedilmedi.")
    return name, _parse_flow_amount(currency, target)[0]


def _goal_replay(existing, fingerprint):
    if existing.fingerprint != fingerprint:
        raise UpdateError("Bu gönderim daha önce farklı bilgilerle kullanıldı. Formu yeniden açın.", "key_conflict")
    return GoalResult(existing, False)


def create_goal(owner, *, name, target, target_date, submission_key, clock=utc_now):
    """FR-016: a past deadline is valid; the same submission makes one goal."""
    require_owner(owner)
    try:
        key = UUID(str(submission_key))
    except ValueError:
        raise UpdateError("Hedef bilgileri geçersiz.") from None
    fingerprint = None
    try:
        with transaction.atomic():
            name, target_minor = _clean_goal(owner, name, target, target_date)
            fingerprint = _fingerprint({
                "kind": "goal_create", "name": name, "target": target_minor, "target_date": target_date.isoformat(),
            })
            existing = Goal.objects.filter(owner=owner, submission_key=key).first()
            if existing:
                return _goal_replay(existing, fingerprint)
            return GoalResult(Goal.objects.create(
                owner=owner, name=name, target_minor=target_minor, target_date=target_date,
                created_at=_aware_utc(clock), submission_key=key, fingerprint=fingerprint,
            ), True)
    except IntegrityError:
        # Another request may have committed the same intent. Query only after rollback.
        existing = Goal.objects.filter(owner=owner, submission_key=key).first()
        if existing:
            return _goal_replay(existing, fingerprint)
        raise
    except OperationalError as error:
        _busy_or_raise(error)


def _locked_goal(owner, goal_id):
    goal = Goal.objects.select_for_update().filter(owner=owner, pk=goal_id).first()
    if goal is None:
        raise UpdateError("Hedef bulunamadı.", "not_found")
    return goal


def _check_ids(goal_id, expected_version):
    if type(goal_id) is not int or type(expected_version) is not int or expected_version < 1:
        raise UpdateError("Hedef bilgileri geçersiz.")


def update_goal(owner, *, goal_id, expected_version, name, target, target_date):
    """Edit an open goal; repeating an edit that is already saved changes nothing."""
    require_owner(owner)
    _check_ids(goal_id, expected_version)
    try:
        with transaction.atomic():
            goal = _locked_goal(owner, goal_id)
            name, target_minor = _clean_goal(owner, name, target, target_date)
            if goal.closed_at is not None:
                raise UpdateError("Kapatılmış hedef düzenlenemez.")
            if (goal.name, goal.target_minor, goal.target_date) == (name, target_minor, target_date):
                return goal
            if goal.version != expected_version:
                raise UpdateError(STALE_GOAL_MESSAGE, "stale")
            goal.name, goal.target_minor, goal.target_date = name, target_minor, target_date
            goal.version += 1
            goal.save(update_fields=["name", "target_minor", "target_date", "version"])
            return goal
    except OperationalError as error:
        _busy_or_raise(error)


def close_goal(owner, *, goal_id, expected_version, clock=utc_now):
    """Close a goal for good (DEC-053); balances stay as they are. Closing it again changes nothing."""
    require_owner(owner)
    _check_ids(goal_id, expected_version)
    try:
        with transaction.atomic():
            goal = _locked_goal(owner, goal_id)
            if goal.closed_at is not None:
                return goal
            if goal.version != expected_version:
                raise UpdateError(STALE_GOAL_MESSAGE, "stale")
            goal.closed_at = _aware_utc(clock)
            goal.version += 1
            goal.save(update_fields=["closed_at", "version"])
            return goal
    except OperationalError as error:
        _busy_or_raise(error)


def goal_list(owner, *, overview):
    """Goals ready to show, nearest deadline first; `overview` is the page's recorded_accounts() result."""
    require_owner(owner)
    active, closed = [], []
    for goal in Goal.objects.filter(owner=owner).order_by("target_date", "pk"):
        is_closed = goal.closed_at is not None
        (closed if is_closed else active).append({
            "id": goal.pk, "name": goal.name, "target": format_minor(goal.target_minor),
            "target_date": goal.target_date, "is_closed": is_closed,
            "overdue": not is_closed and goal.target_date < overview["today"],
            "version": goal.version,
        })
    return {"active": active, "closed": closed}
