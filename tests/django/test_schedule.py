"""TASK-032: monthly report schedule and its command (DEC-056, BR-022, FR-041, SQLite).

Istanbul is UTC+3 all year, so 09:00 there is 06:00 UTC. 1 December 2026 is a Tuesday.
"""

from test_reports import REPORT

SCHEDULE = REPORT + r'''
import io
from datetime import time
from django.core.management import call_command, CommandError
from finance_tracker.django_app import schedule
from finance_tracker.django_app.models import JobOccurrence, ReportSchedule
from finance_tracker.django_app.schedule import resume_schedules, run_due_reports, save_schedule, schedule_summary
NINE = time(9, 0)
def plan(day=1, hour=NINE, when=noon(11, 10), who=owner, version=0, enabled=True):
    return save_schedule(who, expected_version=version, enabled=enabled, month_day=day, at=hour, clock=when)
def run(when):
    return run_due_reports(clock=when)
def counts(**changed):
    return {"done": 0, "failed": 0, "busy": 0, "errors": 0} | changed
def made(who=owner):
    return [(r.period_start, r.generated_at) for r in MonthlyReport.objects.filter(owner=who).order_by("pk")]
def occurrences(who=owner):
    return list(JobOccurrence.objects.filter(owner=who).order_by("pk").values_list("kind", "period_start", "due_at", "status", "report_id"))
def command(*args, when):
    out = io.StringIO()
    with patch("finance_tracker.django_app.management.commands.run_scheduled_jobs.utc_now", side_effect=when):
        try:
            call_command("run_scheduled_jobs", *args, stdout=out, stderr=out)
        except CommandError as error:
            return out.getvalue() + str(error), False
    return out.getvalue(), True
def post(c=None, **changed):
    data = {"enabled": "on", "month_day": "5", "at": "10:30", "expected_version": "0"} | changed
    return (c or web).post("/raporlar/zamanlama/", {name: value for name, value in data.items() if value is not None})
'''


def test_the_due_report_is_made_once(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); make_account(other, "Nakit", "TRY", "1", noon(10, 5))
plan()
assert run(at(2026, 12, 1, 5, 59)) == counts() and not made()
assert run(at(2026, 12, 1, 6, 0)) == counts(done=1)  # exactly at the due time
report = MonthlyReport.objects.get()
assert made() == [(NOV, at(2026, 12, 1, 6, 0)())] and report.payload["wealth"]["subtotal_minor"] == 900000
assert occurrences() == [("report", NOV, at(2026, 12, 1, 6, 0)(), "done", report.pk)]
assert run(at(2026, 12, 1, 6, 5)) == counts() and len(made()) == 1
# A crash between the report and its occurrence: the next run finds the report.
JobOccurrence.objects.all().delete()
assert run(at(2026, 12, 1, 6, 10)) == counts(done=1) and len(made()) == 1
assert occurrences()[0][3:] == ("done", report.pk)
assert not made(other) and not occurrences(other)  # without a schedule nothing happens
assert run(at(2027, 1, 1, 6, 0)) == counts(done=1) and [m for m, _ in made()] == [NOV, d(12, 1)]
''')


def test_a_report_made_by_hand_counts(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); plan(day=5)
first = make(when=noon(12, 2)).report; second = make(first.pk, noon(12, 3)).report
assert run(noon(12, 5)) == counts(done=1) and len(made()) == 2
assert occurrences() == [("report", NOV, at(2026, 12, 5, 6, 0)(), "done", second.pk)]
''')


def test_a_late_run_makes_the_month_before_the_due_date(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); plan(day=28)
assert run(noon(11, 27)) == counts()
late = noon(12, 2)
assert run(late) == counts(done=1)
assert made() == [(d(10, 1), late())] and MonthlyReport.objects.get().period_end == d(10, 31)  # the real time, not the due time
assert occurrences()[0][1:4] == (d(10, 1), at(2026, 11, 28, 6, 0)(), "done")
# The page still makes only the previous month, and the scheduled path only whole months that have ended.
rejects(lambda: make(when=late, start=d(9, 1)), code="stale")
for start in (d(12, 1), d(1, 1, 2027), d(9, 2), d(9, 30)):
    rejects(lambda: generate_report(owner, period_start=start, expected_latest_id=0, scheduled=True, clock=late), code="stale")
assert len(made()) == 1
''')


def test_only_the_latest_of_several_missed_reports_is_made(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(6, 5)); plan(when=noon(6, 10))
assert run(noon(11, 20)) == counts(done=1) and [m for m, _ in made()] == [d(10, 1)]
assert run(noon(11, 21)) == counts() and len(occurrences()) == 1
''')


def test_enabling_or_changing_starts_with_the_next_time(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5))
saved = plan(when=noon(12, 1))  # after 09:00 of the same day
assert (saved.enabled, saved.month_day, saved.at, saved.version, saved.active_from, saved.paused_at) == (True, 1, NINE, 1, noon(12, 1)(), None)
assert run(noon(12, 20)) == counts()
# The same values change nothing at all, with the shown version and with an older one.
for version in (1, 0):
    assert plan(when=noon(12, 20), version=version).active_from == noon(12, 1)() and fresh(saved).version == 1
changed = plan(day=10, when=noon(12, 20), version=1)
assert (changed.version, changed.active_from) == (2, noon(12, 20)()) and run(noon(12, 21)) == counts()
rejects(lambda: plan(day=11, version=1), code="stale")
assert plan(day=10, when=noon(12, 22), version=2, enabled=False).version == 3 and run(noon(1, 11, year=2027)) == counts()
assert plan(day=10, when=noon(1, 12, year=2027), version=3).version == 4 and run(noon(1, 13, year=2027)) == counts()
assert run(noon(2, 10, year=2027)) == counts(done=1) and [m for m, _ in made()] == [d(1, 1, 2027)]
# The change itself falls exactly on a due time: that time has passed.
plan(day=11, when=at(2027, 3, 11, 6, 0), version=4)
assert run(at(2027, 3, 11, 6, 1)) == counts() and len(made()) == 1
''')


def test_the_time_follows_the_zone_of_the_user(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(1, 5, year=2027))
UserSettings.objects.filter(owner=owner).update(timezone="America/New_York")
plan(day=14, hour=time(2, 30), when=noon(3, 1, year=2027))  # the clock jumps from 02:00 to 03:00 that day
assert schedule_summary(owner, clock=noon(3, 2, year=2027))["next_local"] == "2027-03-14 03:00"
assert run(at(2027, 3, 14, 6, 59)) == counts() and run(at(2027, 3, 14, 7, 0)) == counts(done=1)
plan(day=1, hour=time(0, 30), when=noon(3, 15, year=2027), version=1)
# 00:30 on 1 April is 04:30 UTC; the month is the one before the local day.
assert run(at(2027, 4, 1, 4, 29)) == counts() and run(at(2027, 4, 1, 4, 30)) == counts(done=1)
assert [m for m, _ in made()] == [d(2, 1, 2027), d(3, 1, 2027)]
''')


def test_the_month_is_the_one_before_the_local_due_date(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); plan(hour=time(0, 30), when=noon(12, 20))
assert schedule_summary(owner, clock=noon(12, 21))["next_period"] == d(12, 1)
# 00:30 on 1 January in Istanbul is still 31 December in UTC.
assert run(at(2026, 12, 31, 21, 29)) == counts() and run(at(2026, 12, 31, 21, 30)) == counts(done=1)
assert [m for m, _ in made()] == [d(12, 1)] and occurrences()[0][1] == d(12, 1)
''')


def test_a_failed_month_is_not_promised_again(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
FAILED = "Kasım 2026 raporu otomatik olarak oluşturulamadı"
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); plan()
with patch("finance_tracker.django_app.schedule.generate_report", side_effect=UpdateError("x")):
    assert run(noon(12, 1)) == counts(failed=1)
plan(day=20, when=noon(12, 2), version=1)  # the next due time is again one for November, whose result is final
def text():
    with now_is(noon(12, 3)):
        return words(page("/raporlar/"))
assert "Sıradaki rapor: 2027-01-20 09:00 (Aralık 2026)" in text() and FAILED in text(), text()
# The User makes that report by hand: nothing is missing any more, and the schedule still leaves the month out.
make(when=noon(12, 3))
assert FAILED not in text() and "Sıradaki rapor: 2027-01-20 09:00 (Aralık 2026)" in text() and "zaten var" not in text(), text()
assert run(noon(12, 21)) == counts() and run(noon(1, 20, year=2027)) == counts(done=1)
assert [m for m, _ in made()] == [NOV, d(12, 1)]
''')


def test_bad_values_are_refused(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
from django.db import DatabaseError
rejects(plan, code="invalid")  # no account yet
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5))
for bad in ({"day": 0}, {"day": 29}, {"day": True}, {"day": "1"}, {"day": None}, {"hour": "09:00"}, {"hour": None},
            {"hour": time(9, tzinfo=timezone.utc)}, {"enabled": 1}, {"enabled": None}, {"version": -1}, {"version": None}, {"version": True}):
    rejects(lambda: plan(**bad), code="invalid")
rejects(lambda: plan(version=3), code="stale")
assert not ReportSchedule.objects.exists()
saved = plan()
from django.db import transaction
for values in ({"month_day": 0}, {"month_day": 29}, {"version": 0}):  # the database refuses them too
    try:
        with transaction.atomic():
            ReportSchedule.objects.update(**values)
    except DatabaseError:
        continue
    raise AssertionError(values)
report = make().report
row = {"owner": owner, "kind": "report", "due_at": WHEN(), "resolved_at": WHEN()}
for values in ({"status": "done"}, {"status": "failed", "report": report}, {"status": "other", "report": report}):
    try:
        with transaction.atomic():
            JobOccurrence.objects.create(period_start=NOV, **row, **values)
    except DatabaseError:
        continue
    raise AssertionError(values)
''')


def test_a_lost_first_save_is_no_server_error(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5))
saved = plan()
# Another request committed its first save after this one looked.
unseen = patch.object(ReportSchedule.objects, "select_for_update", return_value=ReportSchedule.objects.none())
with unseen:
    assert plan(when=noon(11, 12)) == saved
    rejects(lambda: plan(day=7), code="stale")
row = ReportSchedule.objects.get()
assert (row.month_day, row.version, row.active_from) == (1, 1, noon(11, 10)())
with patch("finance_tracker.django_app.schedule.transaction.atomic", side_effect=OperationalError("database is locked")):
    rejects(plan, code="busy")
''')


def test_one_broken_owner_does_not_stop_the_others(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Gizli kumbara", "TRY", "9876.54", noon(10, 5)); make_account(other, "Nakit", "TRY", "1", noon(10, 5))
plan(); plan(who=other)
real = generate_report
def broken(who, **kwargs):
    if who.pk == owner.pk:
        raise RuntimeError("SELECT secret FROM Gizli kumbara")
    return real(who, **kwargs)
with patch("finance_tracker.django_app.schedule.generate_report", broken):
    text, succeeded = command(when=noon(12, 1))
assert not succeeded and not made() and len(made(other)) == 1 and not occurrences() and len(occurrences(other)) == 1
for private in ("Gizli", "SELECT", "example.invalid", "9876", "RuntimeError"):
    assert private not in text, text
assert "1 done" in text and "1 errors" in text, text
text, succeeded = command(when=noon(12, 1, 5))  # nothing was written down, so the next run tries again
assert succeeded and len(made()) == 1 and len(made(other)) == 1 and "example" not in text
''')


def test_suspended_users_and_admins_get_no_report(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); plan()
for change in ({"is_active": False}, {"is_staff": True}, {"is_superuser": True}):
    User.objects.filter(pk=owner.pk).update(**change)
    assert run(noon(12, 1)) == counts() and not made() and not occurrences(), change
    User.objects.filter(pk=owner.pk).update(is_active=True, is_staff=False, is_superuser=False)
assert run(noon(12, 1)) == counts(done=1)
staff = User.objects.create_user("staff@example.invalid", password, is_staff=True)
for call in (lambda: plan(who=staff), lambda: schedule_summary(staff)):
    rejects(call, exc=PermissionDenied)
''')


def test_busy_is_retried_and_any_other_refusal_is_final(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); plan()
with patch("finance_tracker.django_app.schedule.generate_report", side_effect=UpdateError("x", "busy")):
    text, succeeded = command(when=noon(12, 1))
assert succeeded and "1 busy" in text and not occurrences()
UserSettings.objects.filter(owner=owner).update(reporting_currency="GBP")
assert run(noon(12, 1)) == counts(failed=1) and not made()
assert occurrences() == [("report", NOV, at(2026, 12, 1, 6, 0)(), "failed", None)]
UserSettings.objects.filter(owner=owner).update(reporting_currency="TRY")
assert run(noon(12, 2)) == counts() and not made()  # final
with now_is(noon(12, 2)):
    assert "Kasım 2026 raporu otomatik olarak oluşturulamadı" in words(page("/raporlar/"))
assert run(noon(1, 1, year=2027)) == counts(done=1)
with now_is(noon(1, 2, year=2027)):  # the newest one succeeded
    assert "oluşturulamadı" not in words(page("/raporlar/"))
''')


def test_paused_schedules_wait_for_the_operator(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); make_account(other, "Nakit", "TRY", "1", noon(10, 5))
plan(); untouched = plan(who=other, enabled=False)
ReportSchedule.objects.filter(owner=owner).update(paused_at=noon(11, 20)())
assert run(noon(12, 1)) == counts() and not made()
with now_is(noon(12, 1)):
    text = words(page("/raporlar/"))
    assert "Otomatik raporlar geçici olarak durduruldu" in text and "Sıradaki rapor" not in text
# Saving does not end the pause.
assert plan(day=2, when=noon(12, 1), version=1).paused_at == noon(11, 20)() and run(noon(12, 3)) == counts()
text, succeeded = command("--resume", when=noon(12, 4))
assert succeeded and "1" in text and not made()
row = ReportSchedule.objects.get(owner=owner)
assert (row.paused_at, row.active_from, row.version) == (None, noon(12, 4)(), 2) and fresh(untouched).active_from == noon(11, 10)()
assert run(noon(12, 5)) == counts() and not made()  # nothing that fell due during the pause is made up for
assert resume_schedules(clock=noon(12, 6)) == 0 and fresh(row).active_from == noon(12, 4)()
assert run(noon(1, 2, year=2027)) == counts(done=1) and [m for m, _ in made()] == [d(12, 1)]
''')


def test_the_command_asks_for_no_price(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Euro", "EUR", "10", noon(10, 5)); plan()
with override_settings(PRICE_PROVIDER="frankfurter"), \
     patch("finance_tracker.django_app.price_provider.fetch_rates", side_effect=AssertionError("price request")) as fetch:
    text, succeeded = command(when=noon(12, 1))
assert succeeded and not fetch.called and len(made()) == 1
assert MonthlyReport.objects.get().payload["wealth"]["subtotal_minor"] is None and rounds() == (None, None)
''')


def test_a_scheduled_report_leaves_the_history_to_the_next_visit(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
# Both hold 10 EUR and stay away from 5 January to 31 March; only the first one has a schedule.
JAN_END, FEB_END, MAR_END = d(1, 31, 2027), d(2, 28, 2027), d(3, 31, 2027)
RATES = {d(1, 5, 2027): "40", d(1, 29, 2027): "41", d(2, 26, 2027): "42", MAR_END: "43"}
for who in (owner, other):
    make_account(who, "Euro", "EUR", "10", noon(1, 5, year=2027))
plan(day=28, when=noon(1, 5, year=2027))
on.enable()
with provider(EUR=RATES) as fake:
    for who in (owner, other):
        visit(noon(1, 5, 5, 2027), who)
    calls, before = len(fake.calls), points()
    for month in (1, 2, 3):
        assert run(noon(month, 28, year=2027)) == counts(done=1) and points() == before, month
    assert len(fake.calls) == calls
    # The report of January still has its figures, from the only price there was: 10 x 40, of 5 January.
    january = MonthlyReport.objects.get(owner=owner, period_start=d(1, 1, 2027))
    assert january.wealth_snapshot is None and january.payload["wealth"]["subtotal_minor"] == 40000
    assert january.payload["wealth"]["stale_count"] == 1 and "Euro (2027-01-05)" in january.payload["warnings"][0]
    for who in (owner, other):
        visit(noon(3, 31, year=2027), who)
expected = [(d(1, 5, 2027), 40000, 0, 0), (JAN_END, 41000, 0, 0), (FEB_END, 42000, 0, 0), (MAR_END, 43000, 0, 0)]
assert points() == points(other) == expected
# A month-end point that exists is linked.
assert run(noon(4, 28, year=2027)) == counts(done=1) and points() == expected
march = MonthlyReport.objects.get(owner=owner, period_start=d(3, 1, 2027))
assert march.wealth_snapshot_id == tip(MAR_END).pk and march.payload["wealth"]["subtotal_minor"] == 43000
''')


def test_a_clock_that_steps_back_does_not_fail_the_month(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); plan(hour=time(0, 0))
DUE = at(2026, 11, 30, 21, 0)()  # 00:00 on 1 December in Istanbul; a second earlier it is still November
readings = iter([DUE])
assert run(lambda: next(readings, DUE - timedelta(seconds=1))) == counts(done=1)
assert made() == [(NOV, DUE)] and JobOccurrence.objects.get().resolved_at == DUE
''')


def test_command_creates_no_database_file(run_django, prototype_env):
    run_django(r'''
import django, os
django.setup()
from django.conf import settings
from django.core.management import call_command, CommandError
for args in ((), ("--resume",)):
    try:
        call_command("run_scheduled_jobs", *args)
    except CommandError as error:
        assert "Database unavailable" in str(error), error
    else:
        raise AssertionError("expected CommandError")
assert not os.path.exists(settings.DATABASES["default"]["NAME"])  # a new file would have the wrong mode
''')


def test_command_without_tables_says_nothing_private(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
call_command("migrate", "django_app", "0016", interactive=False, verbosity=0)
for args in ((), ("--resume",)):
    text, succeeded = command(*args, when=noon(12, 1))
    assert not succeeded and "Database unavailable" in text and "django_app" not in text and "SELECT" not in text, text
assert not {"django_app_reportschedule", "django_app_joboccurrence"} & set(connection.introspection.table_names())
call_command("migrate", interactive=False, verbosity=0)
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5))
assert plan().version == 1 and run(noon(12, 1)) == counts(done=1)
call_command("makemigrations", check=True, dry_run=True, verbosity=0)
''')


def test_the_page_saves_a_schedule_and_shows_the_next_report(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
def value(html, name):
    return re.search(rf'<input[^>]*name="{name}"[^>]*>', html)[0]
with now_is(noon(11, 10)):
    assert 'action="/raporlar/zamanlama/' not in page("/raporlar/")  # no account yet
    make_account(owner, "Nakit", "TRY", "9000", noon(10, 5))
    html = page("/raporlar/"); text = words(html)
    assert "checked" not in value(html, "enabled") and 'value="1"' in value(html, "month_day") and 'min="1"' in value(html, "month_day")
    assert 'max="28"' in value(html, "month_day") and 'type="time"' in value(html, "at") and 'value="09:00"' in value(html, "at")
    assert 'value="0"' in value(html, "expected_version") and "Sıradaki rapor" not in text and "Geçmiş zamanlar için rapor oluşturulmaz." in text
    assert not ReportSchedule.objects.exists()  # looking saves nothing
    response = post()
    assert response.status_code == 302 and response.url == "/raporlar/?saved=1"
    saved = ReportSchedule.objects.get()
    assert (saved.owner, saved.enabled, saved.month_day, saved.at, saved.active_from) == (owner, True, 5, time(10, 30), noon(11, 10)())
    html = page(response.url); text = words(html)
    assert 'role="status"' in html and "Otomatik rapor ayarı kaydedildi." in text
    assert "Sıradaki rapor: 2026-12-05 10:30 (Kasım 2026)" in text, text
    assert "checked" in value(html, "enabled") and 'value="5"' in value(html, "month_day") and 'value="10:30"' in value(html, "at")
    assert 'value="1"' in value(html, "expected_version") and "kaydedildi" not in words(page("/raporlar/"))
make(when=noon(12, 1))
with now_is(noon(12, 1)):
    text = words(page("/raporlar/"))
    assert "Sıradaki rapor: 2026-12-05 10:30 (Kasım 2026)" in text and "Kasım 2026 raporu zaten var" in text, text
with now_is(noon(12, 5)):
    text = words(page("/raporlar/"))
    assert "Sıradaki rapor: 2027-01-05 10:30 (Aralık 2026)" in text and "zaten var" not in text, text
    assert post(expected_version="1", enabled=None).status_code == 302 and not ReportSchedule.objects.get().enabled
    assert "Sıradaki rapor" not in words(page("/raporlar/"))
assert "page-wide" in page("/raporlar/")  # the saved reports take the row under the two panels
UserSettings.objects.filter(owner=owner).update(reporting_currency="GBP")
html = page("/raporlar/")
assert 'action="/raporlar/zamanlama/' not in html and "page-wide" not in html
''')


def test_the_page_refuses_bad_and_old_forms_and_keeps_the_input(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
assert post().status_code == 200 and not ReportSchedule.objects.exists()  # no account yet
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5))
for name, bad in (("month_day", "0"), ("month_day", "29"), ("month_day", "x"), ("month_day", ""), ("month_day", "1.5"),
                  ("at", "24:00"), ("at", "x"), ("at", ""), ("at", None)):
    response = post(**{name: bad}); html = response.content.decode()
    assert response.status_code == 200 and "no-store" in response["Cache-Control"], (name, bad)
    assert 'id="zamanlama-hatasi" role="alert" tabindex="-1"' in html and f'id="id_{name}_error"' in html, (name, bad)
    assert "Formu güncel bilgilerle yeniden aç" not in html and (not bad or f'value="{bad}"' in html), (name, bad)
for bad in ("", "-1", "x"):
    assert "Zamanlama bilgileri geçersiz." in words(post(expected_version=bad).content.decode()), bad
assert not ReportSchedule.objects.exists()
assert post().status_code == 302
html = post(month_day="6").content.decode()  # the version shown before the first save
assert "başka bir güncellemeyle değişti" in html and 'href="/raporlar/">Formu güncel bilgilerle yeniden aç' in html
assert 'value="6"' in html and 'action="/raporlar/zamanlama/#zamanlama-hatasi"' in html and ReportSchedule.objects.get().month_day == 5
assert post().status_code == 302 and ReportSchedule.objects.get().version == 1  # a double click
with patch("finance_tracker.django_app.views.save_schedule_service", side_effect=UpdateError("Veritabanı meşgul.", "busy")):
    response = post(month_day="6", expected_version="1")
assert response.status_code == 503 and "Veritabanı meşgul." in response.content.decode()
''')


def test_the_schedule_is_private_to_its_owner(run_django, migrated_prototype):
    run_django(SCHEDULE + r'''
make_account(owner, "Nakit", "TRY", "9000", noon(10, 5)); make_account(other, "Nakit", "TRY", "1", noon(10, 5))
plan(day=17); JobOccurrence.objects.create(owner=owner, kind="report", period_start=NOV, due_at=WHEN(), status="failed", resolved_at=WHEN())
foreign = signed_in(other); text = page("/raporlar/", c=foreign)
assert 'value="17"' not in text and "oluşturulamadı" not in text and "Sıradaki rapor" not in text
assert post(foreign, owner=owner.pk).status_code == 302
assert ReportSchedule.objects.get(owner=owner).month_day == 17 and ReportSchedule.objects.get(owner=other).month_day == 5
staff = signed_in(User.objects.create_user("staff@example.invalid", password, is_staff=True))
assert post(staff).status_code == 403 and ReportSchedule.objects.count() == 2
assert web.get("/raporlar/zamanlama/").status_code == 405
anonymous = Client(HTTP_HOST="127.0.0.1")
assert post(anonymous).url.startswith("/login/") and post(signed_in(owner, csrf=True)).status_code == 403
''')
