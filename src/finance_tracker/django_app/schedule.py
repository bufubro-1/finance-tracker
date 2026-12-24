"""The User's monthly report time and the jobs that fall due: reports and their reminders (FR-041, FR-042, BR-022, DEC-056)."""

from contextlib import suppress
from datetime import time, timedelta
from smtplib import SMTPRecipientsRefused, SMTPResponseException
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.db import IntegrityError, OperationalError, transaction
from django.template.loader import render_to_string
from django.urls import reverse

from finance_tracker.finance_rules import local_date, local_instant, monthly_due_instants, previous_month

from .goals import NO_ACCOUNT_MESSAGE
from .models import Account, JobOccurrence, ReportSchedule, UserSettings
from .reports import generate_report, has_report
from .services import UpdateError, _aware_utc, _busy_or_raise, _owner_zone_name, require_owner, utc_now

INVALID_SCHEDULE_MESSAGE = "Zamanlama bilgileri geçersiz."
STALE_SCHEDULE_MESSAGE = "Zamanlama başka bir güncellemeyle değişti. Formu aşağıdaki bağlantıyla yeniden açıp tekrar deneyin."
REMINDER_LEAD = timedelta(days=3)
MAX_ATTEMPTS = 3
STALE_CLAIM = timedelta(minutes=10)  # an attempt has about ten SMTP steps, each waits at most EMAIL_TIMEOUT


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


def _next_report(schedule, zone, now):
    """Due time and month of the next report. A month with a result is final, so the run after it makes the next one."""
    due = monthly_due_instants(now, schedule.month_day, schedule.at, zone)[1]
    if JobOccurrence.objects.filter(owner=schedule.owner, kind="report", period_start=_period(due, zone)).exists():
        due = monthly_due_instants(due, schedule.month_day, schedule.at, zone)[1]
    return due, _period(due, zone)


def _reminder_state(owner, summary):
    """What the page says about reminder emails; None when there is no next report to remind of."""
    if not settings.REMINDER_EMAIL_FROM:
        return "off"
    job = JobOccurrence.objects.filter(owner=owner, kind="reminder", period_start=summary.get("next_period")).first()
    if job and (job.status == "uncertain" or (job.status == "failed" and job.attempts == MAX_ATTEMPTS)):
        return job.status
    if not owner.email_verified:
        return "unverified"
    return "on" if summary["next_local"] and not summary["next_exists"] else None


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
        due, period = _next_report(schedule, zone, _aware_utc(clock))
        summary |= {
            "next_local": due.astimezone(ZoneInfo(zone)).strftime("%Y-%m-%d %H:%M"),
            "next_period": period, "next_exists": has_report(owner, period),
        }
    return summary | {"reminder": _reminder_state(owner, summary)}


def _live_schedules():
    return ReportSchedule.objects.filter(
        enabled=True, paused_at__isnull=True, owner__is_active=True, owner__is_staff=False, owner__is_superuser=False,
    ).select_related("owner").order_by("pk")


def _run_each(job, counts, clock):
    """Run the job for every live schedule, each owner on their own, and count the outcomes."""
    for schedule in list(_live_schedules()):
        try:
            outcome = job(schedule, clock)
        except Exception:  # one owner's fault must not stop the others
            outcome = "errors"
        if outcome:
            counts[outcome] += 1
    return counts


def _run_report(schedule, clock):
    """Make the latest due report of one owner; the outcome to count, None when nothing is due."""
    now = _aware_utc(clock)  # read once: a clock that steps back must not make a due month look not yet ended
    owner, zone = schedule.owner, _zone_name(schedule.owner)
    due = monthly_due_instants(now, schedule.month_day, schedule.at, zone)[0]
    job = {"owner": owner, "kind": "report", "period_start": _period(due, zone)}
    if due <= schedule.active_from or JobOccurrence.objects.filter(**job).exists():
        return None
    try:
        # 0 means "none seen", so a report that exists already is returned and no revision is added.
        report = generate_report(
            owner, period_start=job["period_start"], expected_latest_id=0, scheduled=True, clock=lambda: now).report
    except UpdateError as error:
        if error.code == "busy":
            return "busy"
        report = None
    status = "done" if report else "failed"
    # A parallel run may have written the same result meanwhile.
    JobOccurrence.objects.get_or_create(
        **job, defaults={"due_at": due, "status": status, "report": report, "resolved_at": now})
    return status


def run_due_reports(*, clock=utc_now):
    """Make every due report; counts per outcome. Must run outside a transaction.

    An unexpected error records nothing, so the next run retries it.
    """
    return _run_each(_run_report, {"done": 0, "failed": 0, "busy": 0, "errors": 0}, clock)


def _due_reminder(schedule, now):
    """(address, job key, due time) of the reminder this owner may get now, from the stored rows; None without one."""
    schedule = _live_schedules().filter(pk=schedule.pk, owner__email_verified=True).first()
    if schedule is None:
        return None
    owner, zone = schedule.owner, _zone_name(schedule.owner)
    report_due, period = _next_report(schedule, zone, now)
    due = local_instant(local_date(report_due, zone) - REMINDER_LEAD, schedule.at, zone)
    if not schedule.active_from < due <= now or has_report(owner, period):
        return None
    return owner.email, {"owner": owner, "kind": "reminder", "period_start": period}, due


def _claim(job, due, now):
    """The committed claim of one attempt, as the query for its row; None if the result is final or another run has it."""
    claim = {"due_at": due, "status": "sending", "claimed_at": now, "resolved_at": None}
    with transaction.atomic(durable=True):
        row, created = JobOccurrence.objects.get_or_create(**job, defaults=claim | {"attempts": 1})
        attempts = 1 if created else row.attempts + 1
        if not created and not JobOccurrence.objects.filter(
                pk=row.pk, status="failed", attempts=row.attempts, attempts__lt=MAX_ATTEMPTS,
        ).update(**claim, attempts=attempts):
            return None
    return JobOccurrence.objects.filter(pk=row.pk, attempts=attempts, status="sending")


def _send(mail, message, still_due):
    """The result of one attempt: "failed" only if the email certainly did not leave. Raises only before the hand-over."""
    try:
        try:
            mail.open()
        except OSError:  # every SMTPException is one
            return "failed"
        if not still_due():  # opening can take a while
            return "failed"
        try:
            return "sent" if mail.send_messages([message]) == 1 else "failed"
        except SMTPRecipientsRefused:  # raised before the message is handed over
            return "failed"
        except SMTPResponseException as error:
            # Any other code can be a lost or unreadable "250": smtplib gives -1, or 25 for one that was cut off.
            return "failed" if 400 <= error.smtp_code <= 599 else "uncertain"
        except Exception:
            return "uncertain"
    finally:
        with suppress(Exception):
            mail.close()


def _run_reminder(schedule, clock):
    """One attempt at the due reminder of one owner; the outcome to count, None when nothing is due."""
    now = _aware_utc(clock)
    reminder = _due_reminder(schedule, now)
    if reminder is None:
        return None
    address, job, due = reminder
    # Before the claim, so that a broken template or setting uses up no attempt.
    message = EmailMessage(
        render_to_string("prototype/reminder_subject.html").strip(),
        render_to_string("prototype/reminder_email.html", {"link": settings.WEBAUTHN_ORIGIN + reverse("reports")}),
        settings.REMINDER_EMAIL_FROM, [address],
    )
    message.message()  # refuses a bad sender or address
    mail = get_connection()
    claim = _claim(job, due, now)
    if claim is None:
        return None
    try:
        # max: a clock that steps back must not use up an attempt.
        status = _send(mail, message, lambda: _due_reminder(schedule, max(now, _aware_utc(clock))) == reminder)
    except Exception:
        claim.update(status="failed", resolved_at=_aware_utc(clock))
        raise
    return status if claim.update(status=status, resolved_at=_aware_utc(clock)) else None


def run_due_reminders(*, clock=utc_now):
    """Send every due reminder email, one attempt per owner; counts per outcome. Must run outside a transaction.

    Nothing happens without a sender. A claim whose process died is never sent again, because its email may have left.
    """
    counts = {"sent": 0, "failed": 0, "uncertain": 0, "errors": 0}
    if not settings.REMINDER_EMAIL_FROM:
        return counts
    now = _aware_utc(clock)
    counts["uncertain"] = JobOccurrence.objects.filter(status="sending", claimed_at__lt=now - STALE_CLAIM).update(
        status="uncertain", resolved_at=now)
    return _run_each(_run_reminder, counts, clock)


def resume_schedules(*, clock=utc_now):
    """End the pause that a restore set; what fell due before now is not made up for."""
    return ReportSchedule.objects.filter(paused_at__isnull=False).update(paused_at=None, active_from=_aware_utc(clock))
