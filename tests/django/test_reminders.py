"""TASK-033: generic reminder email three days before a scheduled report (DEC-056, BR-022, FR-042, TC-045, TC-064, SQLite).

Istanbul is UTC+3 all year: the report of 1 December 09:00 is due at 06:00 UTC and its reminder on 28 November at 06:00 UTC.
Django's own SMTP backend runs over a scripted smtplib client; no test opens a connection.
"""

from test_schedule import SCHEDULE

REMINDER = SCHEDULE + r'''
import smtplib, socket
from django.core import mail
from django.core.mail import DNS_NAME
from finance_tracker.django_app.schedule import run_due_reminders
def no_network(*args, **kwargs):
    raise AssertionError("network")
socket.socket.connect = socket.getaddrinfo = socket.create_connection = no_network
DNS_NAME._fqdn = "host.invalid"  # else Django asks the resolver for the name of this host
SMTP, LOCMEM = ("django.core.mail.backends.%s.EmailBackend" % name for name in ("smtp", "locmem"))
SENDER, ORIGIN = "hatirlatma@sender.invalid", "https://finance.invalid"
reminders_on = override_settings(REMINDER_EMAIL_FROM=SENDER, WEBAUTHN_ORIGIN=ORIGIN, EMAIL_BACKEND=SMTP, EMAIL_HOST="smtp.invalid",
                                 EMAIL_HOST_USER="u", EMAIL_HOST_PASSWORD="p")
reminders_on.enable()

class Client_(smtplib.SMTP):
    """The real sendmail() over scripted replies: an exception is raised, a pair is the answer of the server."""
    script, delivered, timeouts, open_transactions, on_open = {}, [], [], [], None
    def __init__(self, host, port, local_hostname=None, timeout=None):
        self.timeouts.append(timeout); self.does_esmtp = False; self.esmtp_features = {}
        self.step("connect")
    def step(self, name, reply=(250, b"ok")):
        self.open_transactions.append(connection.in_atomic_block)
        reply = self.script.get(name, reply)
        if isinstance(reply, BaseException):
            raise reply
        return reply
    def login(self, user, password):
        self.step("login")
        if Client_.on_open: Client_.on_open()
    def ehlo_or_helo_if_needed(self): pass
    def _rset(self): pass
    def close(self): pass
    def mail(self, sender, options=()): return self.step("mail")
    def rcpt(self, recipient, options=()):
        self.recipient = recipient
        return self.step("rcpt")
    def data(self, message):
        reply = self.step("data")
        self.delivered.append(self.recipient)
        return reply
    def quit(self): self.step("quit")
smtplib.SMTP = Client_

def remind(when, **script):
    Client_.script = script
    return run_due_reminders(clock=when)
def mails(**changed):
    return {"sent": 0, "failed": 0, "uncertain": 0, "errors": 0} | changed
def jobs(who=owner):
    return list(JobOccurrence.objects.filter(owner=who, kind="reminder").order_by("pk").values_list("period_start", "status", "attempts"))
def verify(*users, on=True):
    User.objects.filter(pk__in=[u.pk for u in users]).update(email_verified=on)
def text(when, c=None):
    with now_is(when):
        return words(page("/raporlar/", c=c))
make_account(owner, "Gizli kumbara", "TRY", "9876.54", noon(9, 5)); make_account(other, "Nakit", "TRY", "1", noon(9, 5))
verify(owner, other)
DUE = at(2026, 11, 28, 6, 0)
REFUSED = (550, b"mailbox of owner@example.invalid is closed")
'''


def test_the_mail_is_generic_and_goes_to_the_owner_only(run_django, migrated_prototype):
    run_django(REMINDER + r'''
goal_for(name="Paris tatili", target="4321.00", when=noon(11, 9)); goal = Goal.objects.get()
plan()
with override_settings(EMAIL_BACKEND=LOCMEM):
    assert remind(DUE) == mails(sent=1)
message, = mail.outbox
assert (message.to, message.cc, message.bcc, message.recipients()) == ([owner.email], [], [], [owner.email])
assert message.from_email == SENDER and message.subject == "Finance Tracker aylık rapor hatırlatması"
assert not message.attachments and not getattr(message, "alternatives", None)
raw = message.message()
assert not raw.is_multipart() and raw.get_content_type() == "text/plain"
assert sorted(raw.keys()) == sorted(["Content-Type", "MIME-Version", "Content-Transfer-Encoding", "Subject", "From", "To", "Date", "Message-ID"])
body = message.body
assert re.findall(r"\S+://\S+", body) == [ORIGIN + "/raporlar/"]
for part in ("birkaç gün içinde", "otomatik", "giriş yap", "Raporlar", "kapat"):
    assert part in body, body
assert "<" not in body and "&" not in body and not re.search(r"\d", body), body  # no figure, date or id
for private in ("Gizli", "kumbara", "Paris", "9876", "9,876", "4321", "4,321", owner.email, other.email, "token", "?", "Kasım", "TRY", "TL"):
    assert private not in body and private not in message.subject, private
''')


def test_a_blank_sender_keeps_reminders_off(run_django, migrated_prototype):
    run_django(REMINDER + r'''
from finance_tracker.django_app import settings_common
assert settings_common.REMINDER_EMAIL_FROM == "" and settings_common.EMAIL_TIMEOUT == 15
plan()
# Django's dummy backend reports every mail as sent.
with override_settings(REMINDER_EMAIL_FROM="", EMAIL_BACKEND="django.core.mail.backends.dummy.EmailBackend"):
    assert remind(DUE) == mails() and not jobs()
    out, succeeded = command(when=DUE)
    assert succeeded and not jobs() and "Reminders: 0 sent" in out, out
    assert "Hatırlatma e-postası şimdilik gönderilmiyor." in text(DUE) and "3 gün önce" not in text(DUE)
assert remind(DUE) == mails(sent=1)
''')


def test_the_reminder_is_due_from_three_days_before_until_the_report(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan(); plan(who=other)
assert remind(at(2026, 11, 28, 5, 59)) == mails() and not jobs()
assert remind(DUE) == mails(sent=2) and jobs() == jobs(other) == [(NOV, "sent", 1)]
job = JobOccurrence.objects.get(owner=owner)
assert (job.due_at, job.claimed_at, job.resolved_at, job.report_id) == (DUE(), DUE(), DUE(), None)
assert remind(noon(11, 29)) == mails() and sorted(Client_.delivered) == sorted([owner.email, other.email])
# Late, but still before the report; and never at its due time.
JobOccurrence.objects.all().delete()
assert remind(at(2026, 12, 1, 6, 0)) == mails() and not jobs()
assert remind(at(2026, 12, 1, 5, 59)) == mails(sent=2)
assert Client_.timeouts and set(Client_.timeouts) == {15} and not any(Client_.open_transactions)
''')


def test_the_reminder_falls_in_the_month_before_an_early_report(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan(day=3)  # 3 January 2027; the reminder is due on 31 December 2026
assert remind(at(2026, 11, 30, 6, 0)) == mails(sent=1) and jobs()[-1] == (NOV, "sent", 1)
assert remind(at(2026, 12, 31, 5, 59)) == mails() and remind(at(2026, 12, 31, 6, 0)) == mails(sent=1)
assert jobs()[-1] == (d(12, 1), "sent", 1)
plan(who=other, hour=time(0, 30), when=noon(12, 20))
# 00:30 on 1 January in Istanbul is still 31 December in UTC, and the reminder of 29 December is due on the 28th.
assert remind(at(2026, 12, 28, 21, 29)) == mails() and remind(at(2026, 12, 28, 21, 30)) == mails(sent=1)
assert jobs(other) == [(d(12, 1), "sent", 1)] and JobOccurrence.objects.get(owner=other).due_at == at(2026, 12, 28, 21, 30)()
''')


def test_the_reminder_keeps_the_local_time_over_a_clock_change(run_django, migrated_prototype):
    run_django(REMINDER + r'''
UserSettings.objects.filter(owner=owner).update(timezone="America/New_York")
plan(day=15, hour=time(9, 0), when=noon(3, 1, year=2027))  # the clock changes on 14 March: 14:00 UTC before, 13:00 after
assert remind(at(2027, 3, 12, 13, 59)) == mails() and remind(at(2027, 3, 12, 14, 0)) == mails(sent=1)
plan(day=17, hour=time(2, 30), when=noon(3, 13, year=2027), version=1)  # 02:30 of 14 March does not exist
JobOccurrence.objects.all().delete()
assert remind(at(2027, 3, 14, 6, 59)) == mails() and remind(at(2027, 3, 14, 7, 0)) == mails(sent=1)
''')


def test_enabling_inside_the_three_days_sends_nothing(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan(when=noon(11, 29))
assert remind(noon(11, 30)) == mails() and not jobs()
plan(who=other, when=DUE)  # exactly at the due time counts as passed
assert remind(noon(11, 28)) == mails()
assert remind(at(2026, 12, 29, 6, 0)) == mails(sent=2) and jobs() == [(d(12, 1), "sent", 1)]
''')


def test_a_month_gets_one_reminder_also_after_a_change(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan(); assert remind(DUE) == mails(sent=1)
plan(day=20, when=noon(11, 29), version=1)  # still a report of November
assert remind(noon(12, 18)) == mails() and jobs() == [(NOV, "sent", 1)]
''')


def test_a_month_with_a_report_or_a_final_job_gets_no_reminder(run_django, migrated_prototype):
    run_django(REMINDER + r'''
NEXT = "Sıradaki rapor: 2027-01-20 09:00 (Aralık 2026)"
plan(); plan(who=other)
with patch("finance_tracker.django_app.schedule.generate_report", side_effect=UpdateError("x")):
    assert run(noon(12, 1)) == counts(failed=2)
plan(day=20, when=noon(12, 2), version=1)
assert NEXT in text(noon(12, 18)) and remind(noon(12, 18)) == mails() and not jobs()
assert remind(noon(1, 18, year=2027)) == mails(sent=1) and jobs() == [(d(12, 1), "sent", 1)]  # the report that the page named
# The User made the report by hand; there is no job row.
JobOccurrence.objects.all().delete(); make(when=noon(12, 3))
assert "Kasım 2026 raporu zaten var" in text(noon(12, 18)) and remind(noon(12, 18)) == mails() and not jobs()
# A month that the schedule has already made is over as well: the page names the next one.
assert run(noon(12, 20)) == counts(done=2)  # both rows were deleted above
plan(day=25, when=noon(12, 21), version=2)
assert "Sıradaki rapor: 2027-01-25 09:00 (Aralık 2026)" in text(noon(12, 23)) and remind(noon(12, 23)) == mails()
''')


def test_a_certain_failure_is_failed_and_an_unclear_one_is_uncertain(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan()
DENIED = smtplib.SMTPAuthenticationError(535, b"owner@example.invalid")
for status, script in (
    ("failed", {"connect": TimeoutError("smtp.invalid")}),
    ("failed", {"connect": ConnectionRefusedError()}),
    ("failed", {"connect": smtplib.SMTPServerDisconnected("x")}),
    ("failed", {"login": DENIED}),
    ("failed", {"login": DENIED, "quit": smtplib.SMTPException("x")}),
    ("failed", {"rcpt": REFUSED}),
    ("failed", {"mail": REFUSED}),
    ("failed", {"data": (451, b"later")}),
    ("failed", {"data": (554, b"no")}),
    ("failed", {"data": smtplib.SMTPDataError(421, b"bye")}),
    ("uncertain", {"mail": smtplib.SMTPServerDisconnected("x")}),
    ("uncertain", {"data": TimeoutError("x")}),
    ("uncertain", {"data": smtplib.SMTPServerDisconnected("x")}),
    ("uncertain", {"data": RuntimeError("x")}),
    ("uncertain", {"data": TimeoutError("x"), "quit": TimeoutError("x")}),
    ("sent", {"quit": TimeoutError("x")}),
    ("sent", {"quit": smtplib.SMTPResponseException(421, b"x")}),
    ("sent", {}),
):
    assert remind(DUE, **script) == mails(**{status: 1}) and jobs() == [(NOV, status, 1)], (script, jobs())
    assert JobOccurrence.objects.get().resolved_at == DUE()
    JobOccurrence.objects.all().delete()
with patch("django.core.mail.backends.smtp.EmailBackend.send_messages", return_value=0):
    assert remind(DUE) == mails(failed=1)
assert not any(Client_.open_transactions)
''')


def test_only_a_real_refusal_of_the_message_is_certain(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan()
# smtplib gives -1 for a reply without a number and 25 for a "250" that was cut off: the server may have taken the email.
wrong = []
for code in (-1, 2, 25, 200, 251, 299, 354, 399, 600):
    first, second = remind(DUE, data=(code, b"x")), remind(noon(11, 28))
    if (first, second, jobs(), len(Client_.delivered)) != (mails(uncertain=1), mails(), [(NOV, "uncertain", 1)], 1):
        wrong.append((code, first, second, jobs()))
    JobOccurrence.objects.all().delete(); Client_.delivered.clear()
assert not wrong, wrong
for code in (400, 599):
    assert remind(DUE, data=(code, b"x")) == mails(failed=1), code
    JobOccurrence.objects.all().delete()
# A refused recipient is certain with any code, because smtplib raises it before it hands the message over.
Client_.delivered.clear()
for code in (-1, 25, 252, 421, 550):
    assert remind(DUE, rcpt=(code, b"x")) == mails(failed=1) and not Client_.delivered, code
    JobOccurrence.objects.all().delete()
''')


def test_the_page_promises_a_reminder_only_for_a_report_to_come(run_django, migrated_prototype):
    run_django(REMINDER + r'''
PROMISE = "Rapordan 3 gün önce hatırlatma e-postası gönderilir."
def check(shown, when=noon(11, 20)):
    html = text(when)
    assert (PROMISE in html) is shown and ("hatırlatma" in html.lower()) is shown, html
check(False)  # no schedule yet
plan(day=5); check(True)
ReportSchedule.objects.update(enabled=False); check(False)
ReportSchedule.objects.update(enabled=True, paused_at=WHEN()); check(False)
ReportSchedule.objects.update(paused_at=None); check(True)
make(when=noon(12, 1))
assert "Kasım 2026 raporu zaten var" in text(noon(12, 1)); check(False, noon(12, 1))
check(True, noon(12, 5))  # the next one is December's
# The other states do not depend on a next report.
ReportSchedule.objects.update(enabled=False); verify(owner, on=False)
assert "E-posta adresiniz doğrulanmadığı için" in text(noon(12, 5))
with override_settings(REMINDER_EMAIL_FROM=""):
    assert "Hatırlatma e-postası şimdilik gönderilmiyor." in text(noon(12, 5))
''')


def test_three_attempts_over_runs_and_no_fourth(run_django, migrated_prototype):
    run_django(REMINDER + r'''
FINAL = "Sıradaki raporun hatırlatma e-postası gönderilemedi."
plan()
assert "Rapordan 3 gün önce hatırlatma e-postası gönderilir." in text(noon(11, 20))
for number in (1, 2, 3):
    assert FINAL not in text(noon(11, 28, number))
    assert remind(noon(11, 28, number), rcpt=REFUSED) == mails(failed=1) and jobs() == [(NOV, "failed", number)]
assert remind(noon(11, 28, 4)) == mails() and jobs() == [(NOV, "failed", 3)] and not Client_.delivered
assert FINAL in text(noon(11, 28, 5)) and "Rapordan 3 gün önce" not in text(noon(11, 28, 5))
assert FINAL not in text(noon(12, 2))  # another report is next by then
# A retry that succeeds is final too.
plan(who=other)
assert remind(noon(11, 28), rcpt=REFUSED) == mails(failed=1) and remind(noon(11, 28, 5)) == mails(sent=1)
assert remind(noon(11, 28, 9)) == mails() and jobs(other) == [(NOV, "sent", 2)] and Client_.delivered == [other.email]
job = JobOccurrence.objects.get(owner=other)
assert (job.claimed_at, job.resolved_at) == (noon(11, 28, 5)(), noon(11, 28, 5)())
''')


def test_a_clock_that_steps_back_uses_up_no_attempt(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan()
readings = iter([DUE(), DUE()])  # the run and the owner; the check after the connection reads an earlier time
assert remind(lambda: next(readings, DUE() - timedelta(seconds=1))) == mails(sent=1) and jobs() == [(NOV, "sent", 1)]
''')


def test_a_connection_that_opens_after_the_report_is_due_sends_nothing(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan()
readings = iter([DUE(), DUE()])
assert remind(lambda: next(readings, at(2026, 12, 1, 6, 0)())) == mails(failed=1) and not Client_.delivered
''')


def test_no_retry_once_the_report_is_due_or_exists(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan(day=5); plan(day=5, who=other)
assert remind(noon(12, 2), connect=TimeoutError()) == mails(failed=2)
make(when=noon(12, 3))
assert remind(noon(12, 3)) == mails(sent=1) and jobs() == [(NOV, "failed", 1)] and jobs(other) == [(NOV, "sent", 2)]
JobOccurrence.objects.filter(owner=other).update(status="failed", attempts=1)
assert remind(noon(12, 5)) == mails() and jobs(other) == [(NOV, "failed", 1)]
''')


def test_an_unclear_send_is_never_repeated(run_django, migrated_prototype):
    run_django(REMINDER + r'''
UNCLEAR = "Sıradaki raporun hatırlatma e-postası ulaşmamış olabilir; yeniden gönderilmez."
plan(); plan(who=other)
assert remind(noon(11, 28), data=TimeoutError()) == mails(uncertain=2)
assert remind(noon(11, 28, 5)) == mails() and jobs() == [(NOV, "uncertain", 1)] and not Client_.delivered and UNCLEAR in text(noon(11, 28, 5))
# A process that died while sending: fresh rows are left alone, also when the owner is suspended meanwhile.
JobOccurrence.objects.update(status="sending", resolved_at=None)
User.objects.filter(pk=other.pk).update(is_active=False)
assert remind(noon(11, 28, 10)) == mails() and jobs() == jobs(other) == [(NOV, "sending", 1)] and UNCLEAR not in text(noon(11, 28, 10))
assert remind(noon(11, 28, 11)) == mails(uncertain=2) and jobs() == jobs(other) == [(NOV, "uncertain", 1)]
assert remind(noon(11, 28, 12)) == mails() and not Client_.delivered and UNCLEAR in text(noon(11, 28, 12))
assert JobOccurrence.objects.get(owner=owner).resolved_at == noon(11, 28, 11)()
# Ten minutes count from the last attempt, not from the first one.
JobOccurrence.objects.filter(owner=owner).update(status="failed")
Client_.on_open = lambda: jobs() == [(NOV, "sending", 2)] or no_network()
assert remind(noon(11, 29)) == mails(sent=1) and JobOccurrence.objects.get(owner=owner).claimed_at == noon(11, 29)()
''')


def test_a_late_result_does_not_overwrite_a_final_one(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan()
Client_.on_open = lambda: JobOccurrence.objects.update(status="uncertain", resolved_at=WHEN())
assert remind(DUE) == mails() and jobs() == [(NOV, "uncertain", 1)]
''')


def test_an_smtp_fault_never_touches_the_reports(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan(); plan(day=4, who=other)  # on 1 December one report and the reminder of another one are due
Client_.script = {"connect": TimeoutError("smtp.invalid")}
out, succeeded = command(when=noon(12, 1))
assert succeeded and "Reports: 1 done" in out and "0 sent, 1 failed" in out, out
assert out.index("Reports") < out.index("Reminders") and jobs(other) == [(NOV, "failed", 1)]
with now_is(noon(12, 1)):
    assert "TRY 9,876.54" in words(page(f"/raporlar/{MonthlyReport.objects.get().pk}/"))
''')


def test_the_two_parts_of_the_command_do_not_stop_each_other(run_django, migrated_prototype):
    run_django(REMINDER + r'''
from django.db import DatabaseError
from finance_tracker.django_app.management.commands import run_scheduled_jobs
plan(); plan(day=4, who=other)
with patch("finance_tracker.django_app.schedule.generate_report", side_effect=RuntimeError("SELECT secret")):
    out, succeeded = command(when=noon(12, 1))
assert not succeeded and "1 errors" in out and jobs(other) == [(NOV, "sent", 1)] and "SELECT" not in out, out
JobOccurrence.objects.all().delete()
with patch.object(run_scheduled_jobs, "run_due_reports", side_effect=DatabaseError("SELECT secret")):
    out, succeeded = command(when=noon(12, 1))
assert not succeeded and "Database unavailable" in out and jobs(other) == [(NOV, "sent", 1)] and "SELECT" not in out, out
with patch.object(run_scheduled_jobs, "run_due_reminders", side_effect=DatabaseError("SELECT secret")):
    out, succeeded = command(when=noon(12, 1))
assert not succeeded and "Reports: 1 done" in out and len(made()) == 1 and "SELECT" not in out, out
''')


def test_who_gets_no_reminder(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan(); plan(who=other)
def put(**values):
    User.objects.filter(pk=owner.pk).update(**values)
def put_plan(**values):
    ReportSchedule.objects.filter(owner=owner).update(**values)
for change, undo_change in (
    (lambda: put(email_verified=False), lambda: put(email_verified=True)),
    (lambda: put(is_active=False), lambda: put(is_active=True)),
    (lambda: put(is_staff=True), lambda: put(is_staff=False)),
    (lambda: put(is_superuser=True), lambda: put(is_superuser=False)),
    (lambda: put_plan(enabled=False), lambda: put_plan(enabled=True)),
    (lambda: put_plan(paused_at=WHEN()), lambda: put_plan(paused_at=None)),
):
    change()
    assert remind(DUE) == mails(sent=1) and not jobs() and jobs(other) == [(NOV, "sent", 1)]
    # The same while the first attempt is under way, and before a retry.
    undo_change(); JobOccurrence.objects.all().delete(); ReportSchedule.objects.filter(owner=other).update(enabled=False)
    Client_.delivered.clear(); Client_.on_open = change
    assert remind(DUE) == mails(failed=1) and jobs() == [(NOV, "failed", 1)] and not Client_.delivered
    Client_.on_open = None
    assert remind(noon(11, 28)) == mails() and jobs() == [(NOV, "failed", 1)]
    undo_change()
    assert remind(noon(11, 29)) == mails(sent=1) and Client_.delivered == [owner.email]
    JobOccurrence.objects.all().delete(); ReportSchedule.objects.update(enabled=True)
verify(owner, on=False)
assert "E-posta adresiniz doğrulanmadığı için hatırlatma e-postası gönderilmez." in text(noon(11, 20)) and "3 gün önce" not in text(noon(11, 20))
''')


def test_a_schedule_changed_during_an_earlier_send_counts(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan(); plan(who=other)
Client_.on_open = lambda: ReportSchedule.objects.filter(owner=other).update(enabled=False)
assert remind(DUE) == mails(sent=1) and Client_.delivered == [owner.email] and not jobs(other)
''')


def test_nothing_private_in_output_or_logs(run_django, migrated_prototype):
    result = run_django(REMINDER + r'''
import logging, sys
plan(); plan(who=other)
def outcome(success, **script):
    Client_.script = script
    out, succeeded = command(when=DUE)
    print(out)
    logging.getLogger("finance_tracker").warning("still logging")
    assert succeeded is success, out
    JobOccurrence.objects.all().delete()
    return out
assert "Reminders: 2 sent, 0 failed, 0 uncertain, 0 errors" in outcome(True)
outcome(True, rcpt=REFUSED); outcome(True, data=TimeoutError("PRIVATE-SENTINEL"))
with patch("finance_tracker.django_app.schedule.has_report", side_effect=RuntimeError("PRIVATE-SENTINEL")):
    assert "2 errors" in outcome(False)
# A fault before the mail is handed over is certain, but it is no ordinary failure of the server.
Client_.script = {"connect": UnicodeError("PRIVATE-SENTINEL")}
out, succeeded = command(when=DUE); print(out)
assert not succeeded and "2 errors" in out and jobs() == jobs(other) == [(NOV, "failed", 1)]
JobOccurrence.objects.all().delete()
# A broken sender address is found before an attempt is counted.
with override_settings(REMINDER_EMAIL_FROM="PRIVATE-SENTINEL\n@x"):
    assert "2 errors" in outcome(False)
Client_.script = {}
def broken(period_owner, period):
    if period_owner.pk == owner.pk:
        raise RuntimeError("PRIVATE-SENTINEL")
    return False
with patch("finance_tracker.django_app.schedule.has_report", broken):
    out, succeeded = command(when=DUE); print(out)
assert not succeeded and "1 sent" in out and "1 errors" in out and jobs(other) == [(NOV, "sent", 1)] and not jobs()
''')
    output = result.stdout + result.stderr
    assert "Reminders:" in result.stdout and result.stderr
    for private in ("example.invalid", "sender.invalid", "PRIVATE-SENTINEL", "Gizli", "9876", "Traceback", "RuntimeError", "mailbox", "smtp.invalid"):
        assert private not in output, (private, output)


def test_reminders_do_not_return_after_a_pause(run_django, migrated_prototype):
    run_django(REMINDER + r'''
plan(); plan(who=other)
JobOccurrence.objects.create(owner=other, kind="reminder", period_start=NOV, due_at=DUE(), status="failed", attempts=1, claimed_at=DUE(), resolved_at=DUE())
ReportSchedule.objects.update(paused_at=noon(11, 28)())
command("--resume", when=noon(11, 29))
assert remind(noon(11, 29, 5)) == mails() and not jobs() and jobs(other) == [(NOV, "failed", 1)]
assert remind(at(2026, 12, 29, 6, 0)) == mails(sent=2)
''')


def test_the_database_refuses_mixed_jobs_and_0018_reverses(run_django, migrated_prototype):
    run_django(REMINDER + r'''
from django.db import DatabaseError, transaction
report = make().report
GOOD = {"owner": owner, "period_start": NOV, "due_at": DUE(), "resolved_at": DUE()}
MAIL = {"kind": "reminder", "status": "sent", "attempts": 1, "claimed_at": DUE()}
REPORT_JOB = {"kind": "report", "status": "done", "report": report}
for values in (MAIL | {"report": report}, MAIL | {"status": "done"}, MAIL | {"status": "other"}, MAIL | {"attempts": 0}, MAIL | {"attempts": 4},
               MAIL | {"claimed_at": None}, MAIL | {"resolved_at": None}, MAIL | {"status": "sending"}, MAIL | {"kind": "other"},
               REPORT_JOB | {"status": "sent"}, REPORT_JOB | {"status": "sent", "report": None}, REPORT_JOB | {"attempts": 1},
               REPORT_JOB | {"claimed_at": DUE()}, REPORT_JOB | {"resolved_at": None}, REPORT_JOB | {"status": "sending", "report": None, "resolved_at": None}):
    try:
        with transaction.atomic():
            JobOccurrence.objects.create(**GOOD | values)
    except DatabaseError:
        continue
    raise AssertionError(values)
JobOccurrence.objects.create(**GOOD | REPORT_JOB)
for n, status in enumerate(("sent", "failed", "uncertain", "sending")):
    JobOccurrence.objects.create(**GOOD | MAIL | {"status": status, "period_start": d(1 + n, 1), "resolved_at": None if status == "sending" else DUE()})
def kept():
    with connection.cursor() as cursor:
        cursor.execute("SELECT id, kind, period_start, due_at, status, report_id, resolved_at FROM django_app_joboccurrence WHERE kind = 'report'")
        return cursor.fetchall()
before = kept()
call_command("migrate", "django_app", "0017", interactive=False, verbosity=0)
with connection.cursor() as cursor:
    cursor.execute("SELECT count(*) FROM django_app_joboccurrence")
    assert cursor.fetchone() == (1,) and kept() == before
call_command("migrate", interactive=False, verbosity=0)
job = JobOccurrence.objects.get()
assert kept() == before and (job.attempts, job.claimed_at) == (0, None)
''')
