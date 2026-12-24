"""The User's monthly report time and the jobs that fall due (FR-041, BR-022, DEC-056)."""

from datetime import time
from zoneinfo import ZoneInfo

from django.db import IntegrityError, OperationalError, transaction

from finance_tracker.finance_rules import local_date, monthly_due_instants, previous_month

from .goals import NO_ACCOUNT_MESSAGE
from .models import Account, JobOccurrence, ReportSchedule, UserSettings
from .reports import generate_report, has_report
from .services import UpdateError, _aware_utc, _busy_or_raise, _owner_zone_name, require_owner, utc_now

INVALID_SCHEDULE_MESSAGE = "Zamanlama bilgileri geçersiz."
STALE_SCHEDULE_MESSAGE = "Zamanlama başka bir güncellemeyle değişti. Formu aşağıdaki bağlantıyla yeniden açıp tekrar deneyin."


def _values(schedule):
    return schedule.enabled, schedule.month_day, schedule.at


def save_schedule(owner, *, expected_version, enabled, month_day, at, clock=utc_now):
    """Save the monthly report time; version 0 means no schedule yet.

    A change counts from now on, so a time that has already passed makes no report. The same values change nothing.
    """
    require_owner(owner)
    if (type(expected_version) is not int or expected_version < 0 or type(enabled) is not bool
            or type(month_day) is not int or not 1 <= month_day <= 28 or type(at) is not time or at.tzinfo is not None):
        raise UpdateError(INVALID_SCHEDULE_MESSAGE)
    values = enabled, month_day, at
    try:
        with transaction.atomic():
            if not Account.objects.filter(owner=owner).exists():
                raise UpdateError(NO_ACCOUNT_MESSAGE)
            schedule = ReportSchedule.objects.select_for_update().filter(owner=owner).first()
            if schedule and _values(schedule) == values:
                return schedule
            version = schedule.version if schedule else 0
            if version != expected_version:
                raise UpdateError(STALE_SCHEDULE_MESSAGE, "stale")
            schedule = schedule or ReportSchedule(owner=owner)
            schedule.enabled, schedule.month_day, schedule.at = values
            schedule.active_from = _aware_utc(clock)
            schedule.version = version + 1
            schedule.save()
            return schedule
    except IntegrityError:
        # Another request may have made the first save. Query only after rollback.
        schedule = ReportSchedule.objects.filter(owner=owner).first()
        if schedule is None:
            raise
        if _values(schedule) == values:
            return schedule
        raise UpdateError(STALE_SCHEDULE_MESSAGE, "stale") from None
    except OperationalError as error:
        _busy_or_raise(error)


def _zone_name(owner):
    return _owner_zone_name(UserSettings.objects.filter(owner=owner).first())


def _period(due, zone):
    """A report covers the month before its due date, also when it is made later."""
    return previous_month(local_date(due, zone))[0]


def schedule_summary(owner, *, clock=utc_now):
    """The saved values or the defaults of a new form, the next report and the month of a failed newest one
    while it has no report."""
    require_owner(owner)
    schedule = ReportSchedule.objects.filter(owner=owner).first() or ReportSchedule(month_day=1, at=time(9), version=0)
    newest = JobOccurrence.objects.filter(owner=owner, kind="report").order_by("-period_start").first()
    failed_period = newest.period_start if newest and newest.status == "failed" else None
    summary = {
        "enabled": schedule.enabled, "month_day": schedule.month_day, "at": schedule.at, "version": schedule.version,
        "paused": schedule.paused_at is not None,
        "failed_period": failed_period if failed_period and not has_report(owner, failed_period) else None,
        "next_local": None,
    }
    if schedule.enabled and not summary["paused"]:
        zone = _zone_name(owner)
        due = monthly_due_instants(_aware_utc(clock), schedule.month_day, schedule.at, zone)[1]
        if _period(due, zone) == failed_period:  # final, so the run after it makes the next report
            due = monthly_due_instants(due, schedule.month_day, schedule.at, zone)[1]
        period = _period(due, zone)
        summary |= {
            "next_local": due.astimezone(ZoneInfo(zone)).strftime("%Y-%m-%d %H:%M"),
            "next_period": period, "next_exists": has_report(owner, period),
        }
    return summary


def _run_report(schedule, clock):
    """Make the latest due report of one owner; the outcome to count, None when nothing is due."""
    owner, zone = schedule.owner, _zone_name(schedule.owner)
    due = monthly_due_instants(_aware_utc(clock), schedule.month_day, schedule.at, zone)[0]
    job = {"owner": owner, "kind": "report", "period_start": _period(due, zone)}
    if due <= schedule.active_from or JobOccurrence.objects.filter(**job).exists():
        return None
    try:
        # 0 means "none seen", so a report that exists already is returned and no revision is added.
        report = generate_report(
            owner, period_start=job["period_start"], expected_latest_id=0, scheduled=True, clock=clock).report
    except UpdateError as error:
        if error.code == "busy":
            return "busy"
        report = None
    status = "done" if report else "failed"
    # A parallel run may have written the same result meanwhile.
    JobOccurrence.objects.get_or_create(
        **job, defaults={"due_at": due, "status": status, "report": report, "resolved_at": _aware_utc(clock)})
    return status


def run_due_reports(*, clock=utc_now):
    """Make every due report, each owner on their own; counts per outcome. Must run outside a transaction."""
    counts = {"done": 0, "failed": 0, "busy": 0, "errors": 0}
    schedules = ReportSchedule.objects.filter(
        enabled=True, paused_at__isnull=True, owner__is_active=True, owner__is_staff=False, owner__is_superuser=False,
    ).select_related("owner").order_by("pk")
    for schedule in list(schedules):
        try:
            outcome = _run_report(schedule, clock)
        except Exception:  # one owner's fault must not stop the others; nothing is recorded, so the next run retries
            outcome = "errors"
        if outcome:
            counts[outcome] += 1
    return counts


def resume_schedules(*, clock=utc_now):
    """End the pause that a restore set; what fell due before now is not made up for."""
    return ReportSchedule.objects.filter(paused_at__isnull=False).update(paused_at=None, active_from=_aware_utc(clock))
