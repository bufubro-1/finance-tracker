"""Owner-scoped savings goals; a goal adds no wealth and locks no money (FR-016, BR-020)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError, OperationalError, transaction

from finance_tracker.finance_rules import goal_progress, indicative_monthly_saving

from .account_rules import clean_goal_name, format_minor
from .models import Account, Goal, GoalAccountLink, UserSettings
from .services import (
    UpdateError, _aware_utc, _busy_or_raise, _fingerprint, _parse_flow_amount, _supported_currency,
    require_owner, utc_now,
)

ACCOUNT_NOT_FOUND_MESSAGE = "Bağlanacak hesap bulunamadı."
CLOSED_GOAL_MESSAGE = "Kapatılmış hedef düzenlenemez."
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
                raise UpdateError(CLOSED_GOAL_MESSAGE)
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


def _active_links(owner):
    return GoalAccountLink.objects.filter(owner=owner, released_at__isnull=True)


def _lock_accounts(owner, account_ids):
    """Lock order: Goal, accounts by pk, links. Locked so that two goals settle on an account one after the other."""
    return list(Account.objects.select_for_update().filter(owner=owner, pk__in=account_ids).order_by("pk"))


def _refuse_taken(owner, goal_id, account_ids):
    link = _active_links(owner).filter(account_id__in=account_ids).exclude(goal_id=goal_id).select_related(
        "account", "goal").first()
    if link:
        raise UpdateError(f"“{link.account.name}” hesabı zaten “{link.goal.name}” hedefine bağlı.", "linked")


def set_goal_accounts(owner, *, goal_id, expected_version, account_ids, clock=utc_now):
    """BR-020: link exactly these whole accounts. Repeating the set that is already linked changes nothing."""
    require_owner(owner)
    _check_ids(goal_id, expected_version)
    wanted = set(account_ids)
    if any(type(pk) is not int for pk in wanted):
        raise UpdateError("Hedef bilgileri geçersiz.")
    try:
        with transaction.atomic():
            goal = _locked_goal(owner, goal_id)
            if goal.closed_at is not None:
                raise UpdateError(CLOSED_GOAL_MESSAGE)
            # Compared here and not in SQL, because an id beyond the column range is an error in SQLite.
            if not wanted <= set(Account.objects.filter(owner=owner).values_list("pk", flat=True)):
                raise UpdateError(ACCOUNT_NOT_FOUND_MESSAGE, "not_found")
            links = _active_links(owner).filter(goal=goal)
            linked = set(links.values_list("account_id", flat=True))
            if wanted == linked:
                return goal
            if goal.version != expected_version:
                raise UpdateError(STALE_GOAL_MESSAGE, "stale")
            added, instant = wanted - linked, _aware_utc(clock)
            for account in _lock_accounts(owner, wanted ^ linked):
                if account.pk in added and account.archived_at is not None:
                    raise UpdateError(f"“{account.name}” arşivde. Arşivdeki hesap hedefe bağlanamaz.")
            _refuse_taken(owner, goal.pk, added)
            links.filter(account_id__in=linked - wanted).update(released_at=instant)
            GoalAccountLink.objects.bulk_create(
                GoalAccountLink(owner=owner, goal=goal, account_id=pk, created_at=instant) for pk in sorted(added)
            )
            goal.version += 1
            goal.save(update_fields=["version"])
            return goal
    except IntegrityError:
        # Another goal may have taken an account. Query only after rollback.
        _refuse_taken(owner, goal_id, wanted)
        raise
    except OperationalError as error:
        _busy_or_raise(error)


def close_goal(owner, *, goal_id, expected_version, clock=utc_now):
    """Close a goal for good and release its accounts (DEC-053); balances stay. Closing it again changes nothing."""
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
            links = _active_links(owner).filter(goal=goal)
            _lock_accounts(owner, links.values("account_id"))
            links.update(released_at=goal.closed_at)
            goal.version += 1
            goal.save(update_fields=["closed_at", "version"])
            return goal
    except OperationalError as error:
        _busy_or_raise(error)


def _progress(goal, links, overview):
    """Facts of an active goal ready to show; percent None means that the value is unknown."""
    if not links:
        return {"linked": False}
    cards = {card["id"]: card for card in overview["accounts"]}
    archived_ids = {account["id"] for account in overview["archived"]}
    parts, stale, archived = [], False, []
    for link in links:
        card = cards.get(link.account_id)
        if card is not None:
            parts += card["parts"]
            stale = stale or card["stale"]
        elif link.account_id in archived_ids:
            archived.append(link.account.name)
        else:
            parts.append(None)  # changed after the overview was read, so unknown and not zero
    facts = {"linked": True, "percent": None, "overflow": False, "stale": stale, "archived": archived, "status": None}
    if parts and all(part is None for part in parts):
        return facts
    try:
        result = goal_progress(goal.target_minor, parts)
    except ValueError:
        return facts | {"overflow": True}
    saving = indicative_monthly_saving(
        goal.target_minor, result.known_minor, overview["today"], goal.target_date,
        valuation_complete=result.unknown_count == 0 and not stale,
    )
    return facts | {
        "percent": f"%{Decimal(result.tenths).scaleb(-1)}", "tenths": result.tenths,
        "known": format_minor(result.known_minor), "remaining": format_minor(result.remaining_minor),
        "excess": format_minor(result.excess_minor) if result.excess_minor else None,
        "incomplete": result.unknown_count > 0, "status": saving.status.value, "months": saving.opportunities,
        "monthly": None if saving.amount_minor is None else format_minor(saving.amount_minor),
    }


def goal_list(owner, *, overview):
    """Goals ready to show, nearest deadline first; `overview` is the page's recorded_accounts() result."""
    require_owner(owner)
    active, closed = [], []
    # Goals before links: if the links change in between, saving the form is refused as stale and undoes nothing.
    goals = list(Goal.objects.filter(owner=owner).order_by("target_date", "pk"))
    links = {}
    for link in _active_links(owner).select_related("account").order_by("account__name", "account_id"):
        links.setdefault(link.goal_id, []).append(link)
    for goal in goals:
        is_closed = goal.closed_at is not None
        own = links.get(goal.pk, [])
        progress = None if is_closed else _progress(goal, own, overview)
        (closed if is_closed else active).append({
            "id": goal.pk, "name": goal.name, "target": format_minor(goal.target_minor),
            "target_date": goal.target_date, "is_closed": is_closed,
            "overdue": not is_closed and goal.target_date < overview["today"] and progress.get("status") != "funded",
            "version": goal.version,
            "accounts": [{"id": link.account_id, "name": link.account.name} for link in own],
            "progress": progress,
        })
    return {"active": active, "closed": closed}


def goal_account_options(goals, goal_id, overview):
    """Account choices of one active goal, from goal_list() and its overview: the cards plus linked accounts without one."""
    linked, other_goals = {}, {}
    for goal in goals["active"]:
        for account in goal["accounts"]:
            if goal["id"] == goal_id:
                linked[account["id"]] = account
            else:
                other_goals[account["id"]] = goal["name"]
    options = [
        card | {"linked": card["id"] in linked, "other_goal": other_goals.get(card["id"]), "incomplete": None in card["parts"]}
        for card in overview["accounts"]
    ]
    shown = {card["id"] for card in overview["accounts"]}
    archived_ids = {account["id"] for account in overview["archived"]}
    return options + [
        account | {"linked": True, "other_goal": None, "archived": account["id"] in archived_ids}
        for account in linked.values() if account["id"] not in shown
    ]
