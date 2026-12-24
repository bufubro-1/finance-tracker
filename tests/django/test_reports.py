"""TASK-031: saved reports of the previous local calendar month (TC-066, report parts of TC-069 and TC-072, SQLite).

Figures are calculated by hand in the comments. The reporting currency is TRY.
"""

from test_history import HISTORY_SETUP

REPORT = HISTORY_SETUP + r'''
import copy
from django.db import IntegrityError
from finance_tracker.django_app import reports
from finance_tracker.django_app.financial_profile import save_profile
from finance_tracker.django_app.goals import close_goal, create_goal, goal_list, set_goal_accounts
from finance_tracker.django_app.models import Goal, MonthlyReport
from finance_tracker.django_app.reports import generate_report, report_detail, report_list
NOV, NOV_END, WHEN = d(11, 1), d(11, 30), noon(12, 10)
def make(expected=0, when=WHEN, who=owner, start=NOV):
    return generate_report(who, period_start=start, expected_latest_id=expected, clock=when)
def goal_for(*accounts, name="Tatil", target="500.00", who=owner, when=WHEN):
    item = create_goal(who, name=name, target=target, target_date=d(6, 1, 2027), submission_key=uuid4(), clock=when).goal
    set_goal_accounts(who, goal_id=item.pk, expected_version=1, account_ids=[a.pk for a in accounts], clock=when)
    return fresh(item)
def words(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html.split("<main", 1)[1].split("</main>", 1)[0]).split())
def page(path, status=200, c=None):
    response = (c or web).get(path)
    assert response.status_code == status, (path, response.status_code)
    assert "no-store" in response["Cache-Control"]
    return response.content.decode()
def frozen(html):
    """The page without its live part, the list of revisions."""
    head, rest = html.split("<main", 1)[1].split('<section class="page-panel" aria-labelledby="revisions-heading">')
    return head
def send(expected, start="2026-11-01", c=None):
    return (c or web).post("/raporlar/olustur/", {"period_start": start, "expected_latest_id": expected})
web = signed_in(owner)
'''


def test_report_exists_without_fresh_data_or_profile(run_django, migrated_prototype):
    run_django(REPORT + r'''
tl = make_account(owner, "Nakit", "TRY", "9000", noon(10, 5))  # nothing was entered or opened since
result = make()
report = fresh(result.report)
assert result.created and (report.period_start, report.period_end, report.generated_at) == (NOV, NOV_END, WHEN())
assert (report.currency, report.minor_unit_scale, report.calculation_version, report.supersedes_id, report.wealth_snapshot_id) == ("TRY", 2, 1, None, None)
source = BalanceObservation.objects.get(account=tl)
assert report.payload["wealth"] == {"subtotal_minor": 900000, "unknown_count": 0, "stale_count": 0, "lines": [{
    "account_id": tl.pk, "account": "Nakit", "unit": "TL", "asset_id": None, "quantity": "9000", "unit_price": None, "price_date": None,
    "value_minor": 900000, "observation_date": "2026-10-05", "stale": False, "issue": "",
    "balance_observation_id": source.pk, "holding_observation_id": None, "price_observation_id": None}]}
assert report.payload["movements"] == {"in_minor": 0, "out_minor": 0, "net_minor": 0, "lines": []}
assert (report.payload["goals"], report.payload["warnings"]) == ([], [])
assert dates() == [d(12, 10)]  # the visit saved its own day; no point was forced on the end of the month
with now_is(WHEN):
    text = words(page(f"/raporlar/{report.pk}/"))
for part in ("Kasım 2026 raporu", "2026-11-01 – 2026-11-30", "Oluşturma: 2026-12-10 15:00", "TRY 9,000.00",
             "Bu ay için kaydedilen hareket yok.", "Etkin hedef yok."):
    assert part in text, (part, text)
''')


def test_pending_point_still_gives_a_warned_value(run_django, migrated_prototype):
    run_django(REPORT + r'''
soon = noon(12, 3)  # the point of 30 November waits seven days for a price
def with_euro(who, price_day=None):
    make_account(who, "Nakit", "TRY", "1000", noon(11, 1)); euro = make_account(who, "Euro", "EUR", "10", noon(11, 1))
    if price_day:
        price(asset_for(who, "EUR"), "100", price_day, noon(11, 1))
    visit(noon(11, 1, 5), who)
    report = make(when=soon, who=who).report
    assert report.wealth_snapshot is None and NOV_END not in dates(who)
    return report
missing = with_euro(owner)
wealth = missing.payload["wealth"]
assert (wealth["subtotal_minor"], wealth["unknown_count"], wealth["stale_count"]) == (100000, 1, 0)
assert [(line["issue"], line["value_minor"], line["quantity"], line["unit"]) for line in wealth["lines"]] == [
    ("", 100000, "1000", "TL"), ("missing_price", None, "10", "EUR")]
assert missing.payload["warnings"] == ["Ay sonu fiyatı bilinmeyen hesaplar: Euro."]
text = words(page(f"/raporlar/{missing.pk}/"))
assert "Bilinen ara toplam TRY 1,000.00" in text and "Fiyat yok" in text, text

old = with_euro(other, d(11, 1))
wealth = old.payload["wealth"]
assert (wealth["subtotal_minor"], wealth["unknown_count"], wealth["stale_count"]) == (200000, 0, 1)
assert (wealth["lines"][1]["unit_price"], wealth["lines"][1]["price_date"], wealth["lines"][1]["stale"]) == ("100", "2026-11-01", True)
assert wealth["lines"][1]["price_observation_id"] == PriceObservation.objects.get(owner=other).pk
assert old.payload["warnings"] == ["7 günden eski fiyatla hesaplanan hesaplar: Euro (2026-11-01)."]
assert "Eski fiyat" in words(page(f"/raporlar/{old.pk}/", c=signed_in(other)))
''')


def test_missing_balance_is_unknown_and_named(run_django, migrated_prototype):
    run_django(REPORT + r'''
acc = make_account(owner, "Nakit", "TRY", "50", noon(11, 1))
Account.objects.filter(pk=acc.pk).update(created_at=noon(10, 1)())  # open in November, its first balance is of December
BalanceObservation.objects.update(effective_date=d(12, 2))
payload = make().report.payload
assert payload["wealth"]["lines"][0]["issue"] == "missing_balance" and payload["wealth"]["lines"][0]["quantity"] is None
assert payload["wealth"]["subtotal_minor"] is None  # nothing is known, and unknown is never zero
assert payload["warnings"] == ["Ay sonu bakiyesi bilinmeyen hesaplar: Nakit."]
text = words(page(f"/raporlar/{MonthlyReport.objects.get().pk}/"))
assert "Bilinen ara toplam Bilinmiyor" in text and "Bakiye bilinmiyor" in text, text
''')


def test_a_legacy_account_with_several_assets_keeps_all_of_them(run_django, migrated_prototype):
    """Such rows are older than DEC-048; only SQLite can still hold them."""
    run_django(REPORT + r'''
euro = make_account(owner, "Karma", "EUR", "10.00", noon(11, 5))
gold = Asset.objects.create(owner=owner, kind="gold", currency="", unit="gram", karat=0)
batch = UpdateBatch.objects.create(owner=owner, submission_key=uuid4(), fingerprint="g" * 64, recorded_at=noon(11, 6)())
HoldingObservation.objects.create(owner=owner, account=euro, asset=gold, batch=batch, quantity=Decimal("3"),
                                  effective_date=d(11, 6), recorded_at=noon(11, 6)(), origin="owner")
wealth = make().report.payload["wealth"]
assert wealth["unknown_count"] == 1  # one account without a complete value
assert [(line["unit"], line["quantity"], line["issue"]) for line in wealth["lines"]] == [
    ("EUR", "10", "missing_price"), ("Gram altın", "3", "missing_price")], wealth["lines"]
''')


def test_month_without_accounts_has_a_warning(run_django, migrated_prototype):
    run_django(REPORT + r'''
assert str(rejects(make, code="invalid")) == "Önce bir hesap oluşturun."
assert "Önce bir hesap oluşturun." in words(page("/raporlar/")) and "/raporlar/olustur/" not in page("/raporlar/")
assert "Önce bir hesap oluşturun." in words(send(0).content.decode()) and not MonthlyReport.objects.exists()
make_account(owner, "Yeni", "TRY", "70", noon(12, 2))
report = make().report
assert report.payload["wealth"] == {"subtotal_minor": None, "unknown_count": 0, "stale_count": 0, "lines": []}
assert report.payload["warnings"] == ["2026-11-30 tarihinde açık hesabınız yoktu; ay sonu değeri bilinmiyor."]
text = words(page(f"/raporlar/{report.pk}/"))
assert "Bilinen ara toplam Bilinmiyor" in text and "70.00" not in text, text
''')


def test_saved_point_is_linked_and_a_difference_is_said(run_django, migrated_prototype):
    run_django(REPORT + r'''
make_account(owner, "Euro", "EUR", "10", noon(11, 1)); eur = asset_for(owner, "EUR")
price(eur, "100", NOV, noon(11, 1)); visit(noon(11, 1, 5))
price(eur, "110", NOV_END, noon(11, 30))
first = make().report
point = tip(NOV_END)  # saved by the report's own capture
assert first.wealth_snapshot_id == point.pk and first.payload["wealth"]["subtotal_minor"] == point.subtotal_minor == 110000
assert first.payload["warnings"] == []
price(eur, "120", NOV_END, noon(12, 10, 5))  # the past point stays, the report uses the corrected price
second = make(first.pk, noon(12, 10, 10)).report
assert second.wealth_snapshot_id == point.pk == tip(NOV_END).pk and second.payload["wealth"]["subtotal_minor"] == 120000
assert second.payload["warnings"] == ["Geçmiş'teki nokta farklı kayıtlarla kaydedilmişti."]
assert WealthSnapshot.objects.filter(as_of_date=NOV_END).count() == 1
''')


def test_saved_report_never_changes(run_django, migrated_prototype):
    run_django(REPORT + r'''
tl = make_account(owner, "Nakit", "TRY", "1000", noon(11, 1)); euro = make_account(owner, "Euro", "EUR", "10", noon(11, 1))
eur = asset_for(owner, "EUR")
price(eur, "100", NOV_END, noon(11, 30))
added = flow(tl, "add", "25", noon(12, 1)).movement  # outside the month; its undo changes today's goal value
item = goal_for(tl, euro)
report = make().report
stored, path = copy.deepcopy(MonthlyReport.objects.values().get()), f"/raporlar/{report.pk}/"
with now_is(WHEN):
    before = page(path)
for part in ("Nakit", "Euro", "Tatil", "2026-12-10"):
    assert part in words(before), (part, words(before))
later = noon(12, 20)
rename_account(owner, account_id=tl.pk, expected_version=fresh(tl).version, name="Başka ad")
undo(added, later)
close_goal(owner, goal_id=item.pk, expected_version=fresh(item).version, clock=later)
price(eur, "999", NOV_END, later)
archive(euro, True, later)
UserSettings.objects.filter(owner=owner).update(timezone="America/Los_Angeles")
second = make(report.pk, later).report
assert MonthlyReport.objects.values().get(pk=report.pk) == stored
with now_is(at(2027, 6, 1)):
    after = page(path)
assert frozen(after) == frozen(before) and after != before  # only the list of revisions moved on
assert f'href="/raporlar/{second.pk}/"' in after
assert "Başka ad" in page(f"/raporlar/{second.pk}/")
# The page still opens when the settings are no longer supported.
UserSettings.objects.filter(owner=owner).update(reporting_currency="GBP")
assert frozen(page(path)) == frozen(before)
''')


def test_regeneration_after_a_correction_adds_a_revision(run_django, migrated_prototype):
    run_django(REPORT + r'''
tl = make_account(owner, "Nakit", "TRY", "1000", noon(11, 1))
first = make().report
# 1000 on 20 November is corrected to 800 afterwards.
record_balance_update(owner, changes=[BalanceChange(tl.pk, fresh(tl).version, "800", d(11, 20), "Düzeltme")], submission_key=uuid4(), clock=WHEN)
second = make(first.pk)
assert second.created and second.report.supersedes_id == first.pk
assert [r.payload["wealth"]["subtotal_minor"] for r in MonthlyReport.objects.order_by("pk")] == [100000, 80000]
# A deliberate repetition is a new revision too, although no record changed.
third = make(second.report.pk, noon(12, 10, 30))
assert third.created and third.report.payload["wealth"] == second.report.payload["wealth"] and MonthlyReport.objects.count() == 3
listed, = report_list(owner, clock=WHEN)["reports"]
assert (listed["id"], listed["revisions"]) == (third.report.pk, 3)
revisions = report_detail(owner, second.report.pk)["revisions"]
assert [(r["id"], r["number"], r["is_shown"]) for r in revisions] == [(third.report.pk, 3, False), (second.report.pk, 2, True), (first.pk, 1, False)]
html = page(f"/raporlar/{first.pk}/")
assert [f'href="/raporlar/{r.pk}/"' in html for r in (first, second.report, third.report)] == [False, True, True]
''')


def test_double_submit_makes_one_revision(run_django, migrated_prototype):
    run_django(REPORT + r'''
from django.db import OperationalError
make_account(owner, "Nakit", "TRY", "1000", noon(11, 1))
first = make()
again = make()  # the second click still says "no report yet"
assert first.created and not again.created and again.report.pk == first.report.pk
second = make(first.report.pk)
again = make(first.report.pk)
assert second.created and not again.created and again.report.pk == second.report.pk and MonthlyReport.objects.count() == 2
# A lost race: the other request committed after this one looked. The constraint decides, for the first report and a revision.
for expected, seen in ((0, None), (first.report.pk, first.report)):
    with patch("finance_tracker.django_app.reports._newest", side_effect=[seen, second.report]):
        lost = make(expected)
    assert not lost.created and lost.report.pk == second.report.pk and MonthlyReport.objects.count() == 2
# Nobody else saved anything: that is a busy database, not a repeated click, and any other fault stays a fault.
with patch("finance_tracker.django_app.reports.coherent_read", side_effect=OperationalError("database is locked")):
    rejects(lambda: make(second.report.pk), code="busy")
    assert make(first.report.pk).report.pk == second.report.pk
for fault in (OperationalError("no such table"), IntegrityError("FOREIGN KEY constraint failed")):
    with patch("finance_tracker.django_app.reports.coherent_read", side_effect=fault):
        rejects(lambda: make(second.report.pk), exc=type(fault))
# An id that no page can have shown.
rejects(lambda: make(5, who=(make_account(other, "B", "TRY", "1", noon(11, 1)), other)[1]), code="stale")
for bad in ({"period_start": None}, {"period_start": "2026-11-01"}, {"expected_latest_id": None}, {"expected_latest_id": -1}, {"expected_latest_id": True}):
    rejects(lambda: generate_report(owner, **{"period_start": NOV, "expected_latest_id": 0} | bad, clock=WHEN), code="invalid")
assert MonthlyReport.objects.count() == 2
''')


def test_the_button_saves_once_and_shows_the_report(run_django, migrated_prototype):
    run_django(REPORT + r'''
make_account(owner, "Nakit", "TRY", "1000", noon(11, 1))
def form():
    html = page("/raporlar/")
    return [re.search(rf'name="{name}" value="([^"]*)"', html)[1] for name in ("period_start", "expected_latest_id")], words(html)
with now_is(WHEN):
    values, text = form()
    assert values == ["2026-11-01", "0"] and "Kasım 2026 raporu yok" in text and "Raporu oluştur" in text
    first = send(0); report = MonthlyReport.objects.get()
    assert first.status_code == 302 and first.url == f"/raporlar/{report.pk}/?created=1"
    assert "Rapor kaydedildi." in words(page(first.url))
    twice = send(0)
    assert twice.url == f"/raporlar/{report.pk}/?existing=1" and MonthlyReport.objects.count() == 1
    assert "yeni sürüm oluşturulmadı" in words(page(twice.url)) and "yeni sürüm" not in words(page(f"/raporlar/{report.pk}/"))
    values, text = form()
    assert values == ["2026-11-01", str(report.pk)] and "Kasım 2026 raporu hazır" in text and "Yeni sürüm oluştur" in text
    assert send(report.pk).url.endswith("?created=1") and MonthlyReport.objects.count() == 2
    for bad in ({"expected": "x"}, {"expected": ""}, {"expected": "-1"}, {"expected": "9" * 5000}, {"expected": 0, "start": "x"}, {"expected": 0, "start": "2026-11-31"}):
        response = send(**bad)
        assert response.status_code == 200 and "Rapor bilgileri geçersiz." in words(response.content.decode()), bad
    assert MonthlyReport.objects.count() == 2 and web.get("/raporlar/olustur/").status_code == 405
''')


def test_period_that_moved_on_is_refused(run_django, migrated_prototype):
    run_django(REPORT + r'''
make_account(owner, "Nakit", "TRY", "1000", noon(9, 1))
with now_is(at(2026, 11, 30, 20, 59)):  # 23:59 in Istanbul
    assert 'name="period_start" value="2026-10-01"' in page("/raporlar/")
with now_is(at(2026, 11, 30, 21, 30)):  # 00:30 on 1 December in Istanbul
    response = send(0, "2026-10-01"); html = response.content.decode()
    assert response.status_code == 200 and "Dönem değişti" in words(html) and not MonthlyReport.objects.exists()
    assert 'name="period_start" value="2026-11-01"' in html
    assert send(0).status_code == 302
for start in (d(10, 1), d(12, 1), d(11, 2)):
    rejects(lambda: make(start=start), code="stale")
assert [r.period_start for r in MonthlyReport.objects.all()] == [NOV]
# An older month stays readable.
january = make(when=noon(1, 5, year=2027), start=d(12, 1)).report
with now_is(noon(1, 5, year=2027)):
    text = words(page("/raporlar/"))
    assert text.index("Aralık 2026") < text.index("Kasım 2026") and "Kasım 2026 raporu" in words(page(f"/raporlar/{MonthlyReport.objects.first().pk}/"))
''')


def test_busy_flows_refuse_the_report(run_django, migrated_prototype):
    run_django(REPORT + r'''
from django.db import OperationalError
make_account(owner, "Nakit", "TRY", "1000", noon(11, 1))
busy = UpdateError("x", "busy")
with now_is(WHEN), patch("finance_tracker.django_app.services.resolve_due_occurrences", side_effect=busy):
    rejects(make, code="busy")
    response = send(0); html = response.content.decode()
    assert response.status_code == 503 and "no-store" in response["Cache-Control"]
    assert re.search(r'id="rapor-hatasi" role="alert" tabindex="-1"><p>Veritabanı meşgul', html) and "<h1>Raporlar</h1>" in html
with now_is(WHEN), patch("finance_tracker.django_app.reports.coherent_read", side_effect=OperationalError("database is locked")):
    response = send(0)
    assert response.status_code == 503 and "locked" not in response.content.decode()
assert not MonthlyReport.objects.exists()
''')


def test_due_flows_are_posted_before_the_report(run_django, migrated_prototype):
    run_django(REPORT + r'''
tl = make_account(owner, "Nakit", "TRY", "1000", noon(11, 1))
create_recurring_flow(owner, account_id=tl.pk, name="Maaş", direction="add", amount="50.00", weekday=None, month_day=16,
                      start_date=NOV, submission_key=uuid4(), clock=noon(11, 1))
payload = make().report.payload  # nobody opened the app since: 1000 + 50 of 16 November
assert (payload["wealth"]["subtotal_minor"], payload["movements"]["in_minor"]) == (105000, 5000)
''')


def test_movements_cover_the_whole_calendar_month(run_django, migrated_prototype):
    run_django(REPORT + r'''
tl = make_account(owner, "Nakit", "TRY", "1000", noon(10, 1)); two = make_account(owner, "İkinci", "TRY", "0", noon(10, 1))
flow(tl, "add", "1", at(2026, 10, 31, 20, 59))   # 23:59 on 31 October in Istanbul
flow(tl, "add", "2", at(2026, 10, 31, 21, 1))    # 00:01 on 1 November
undone = flow(tl, "add", "16", noon(11, 15)).movement; undo(undone, noon(11, 16))
flow(tl, "withdraw", "1.50", noon(11, 20))
record_balance_update(owner, changes=[
    BalanceChange(tl.pk, fresh(tl).version, "900", d(11, 25), movement=MovementChange("internal_out", "101.5", two.pk)),
    BalanceChange(two.pk, fresh(two).version, "101.5", d(11, 25), movement=MovementChange("internal_in", "101.5", tl.pk))],
    submission_key=uuid4(), clock=noon(11, 25))
flow(tl, "add", "4", at(2026, 11, 30, 20, 59))   # the last minute of November
flow(tl, "add", "8", at(2026, 11, 30, 21, 1))    # 1 December
report = make().report
moves = report.payload["movements"]
assert (moves["in_minor"], moves["out_minor"], moves["net_minor"]) == (600, 150, 450)
assert [(line["date"], line["label"], line["amount"], line["value_minor"]) for line in moves["lines"]] == [
    ("2026-11-01", "Para eklendi", "2", 200), ("2026-11-20", "Para çekildi", "1.5", -150),
    ("2026-11-25", "Transfer (giden)", "101.5", 0), ("2026-11-25", "Transfer (gelen)", "101.5", 0), ("2026-11-30", "Para eklendi", "4", 400)]
assert [line["counter_account"] for line in moves["lines"]] == [None, None, "İkinci", "Nakit", None]
assert undone.pk not in [line["movement_id"] for line in moves["lines"]]
text = words(page(f"/raporlar/{report.pk}/"))
assert "TRY 6.00" in text and "TRY 1.50" in text and "TRY +4.50" in text and "Kaydedilen hareketler" in text
assert "tüm hareketler" not in text.lower() and "Toplama eklenmez" in text
''')


def test_movements_without_a_usable_price_make_the_totals_unknown(run_django, migrated_prototype):
    run_django(REPORT + r'''
tl = make_account(owner, "Nakit", "TRY", "1000", noon(11, 1)); euro = make_account(owner, "Euro", "EUR", "10", noon(11, 1))
eur = asset_for(owner, "EUR")
flow(tl, "withdraw", "10", noon(11, 2)); flow(euro, "add", "2", noon(11, 20))
WARNING = "Bazı hareketlerin değeri bilinmiyor: o tarihte kullanılabilir fiyat yok veya tutar desteklenen sınırı aşıyor."
def totals(report):
    moves = report.payload["movements"]
    return (moves["in_minor"], moves["out_minor"], moves["net_minor"], moves["lines"][1]["value_minor"], WARNING in report.payload["warnings"])
first = make().report
assert totals(first) == (None, 1000, None, None, True)
text = words(page(f"/raporlar/{first.pk}/"))
assert "Giren Bilinmiyor" in text and "Çıkan TRY 10.00" in text and "Net Bilinmiyor" in text, text
stale = price(eur, "100", d(11, 12), WHEN)  # eight days before the movement
second = make(first.pk).report
assert totals(second) == (None, 1000, None, None, True)
used = price(eur, "110", d(11, 13), WHEN)  # seven days before: usable
third = make(second.pk).report
assert totals(third) == (22000, 1000, 21000, 22000, False)
line = third.payload["movements"]["lines"][1]
assert (line["price_observation_id"], line["unit_price"], line["price_date"]) == (used.pk, "110", "2026-11-13")
assert third.payload["movements"]["lines"][0]["price_observation_id"] is None
''')


def test_a_value_above_the_limit_is_unknown_and_never_a_server_error(run_django, migrated_prototype):
    run_django(REPORT + r'''
MOST = "92233720368547758.07"
make_account(owner, "Bir", "TRY", MOST, noon(11, 1)); make_account(owner, "İki", "TRY", "1", noon(11, 1))
report = make().report
assert report.payload["wealth"]["subtotal_minor"] is None and report.payload["wealth"]["lines"][0]["value_minor"] == 2**63 - 1
assert report.payload["warnings"] == ["Ay sonu toplamı desteklenen sınırı aşıyor."]
assert "Bilinen ara toplam Bilinmiyor" in words(page(f"/raporlar/{report.pk}/")) and "Bilinmiyor" in words(page("/raporlar/"))
gold = make_account(other, "Altın", "gold", MOST, noon(11, 1)); price(asset_for(other, "gold"), "5", NOV_END, noon(11, 30))
flow(gold, "withdraw", "92233720368547750", noon(11, 30, 5)); flow(gold, "add", "92233720368547750", noon(11, 30, 6))
goal_for(gold, who=other)
report = make(who=other).report
assert [line["issue"] for line in report.payload["wealth"]["lines"]] == ["overflow"] and report.payload["movements"]["net_minor"] is None
assert report.payload["warnings"][0] == "Değeri desteklenen sınırı aşan hesaplar: Altın."
assert "Sınırın üstünde" in words(page(f"/raporlar/{report.pk}/", c=signed_in(other)))
''')


def test_payload_has_no_float(run_django, migrated_prototype):
    run_django(REPORT + r'''
tl = make_account(owner, "Nakit", "TRY", "1000.05", noon(11, 1)); gold = make_account(owner, "Altın", "gold", "0.12345678", noon(11, 1))
price(asset_for(owner, "gold"), "4000.12345678", NOV_END, noon(11, 30))
flow(gold, "add", "0.00000001", noon(11, 30, 5))
item = goal_for(tl, gold); goal_for(name="Bağsız"); goal_for(name="Süresi geçmiş")
Goal.objects.filter(name="Süresi geçmiş").update(target_date=d(1, 1))
report = fresh(make().report)
kinds = set()
def walk(value):
    kinds.add(type(value))
    if type(value) is dict:
        assert all(type(key) is str for key in value)
        value = list(value.values())
    if type(value) is list:
        for entry in value:
            walk(entry)
walk(report.payload)
assert kinds == {dict, list, str, int, bool, type(None)}, kinds
line = report.payload["wealth"]["lines"][1]
assert (line["quantity"], line["unit_price"], line["value_minor"]) == ("0.12345679", "4000.12345678", 49384)  # 0.12345679 x 4000.12345678 = 493.842...
moves = report.payload["movements"]
assert (moves["lines"][0]["amount"], moves["lines"][0]["value_minor"], moves["in_minor"]) == ("0.00000001", 0, 0)
page(f"/raporlar/{report.pk}/")
''')


def test_goals_are_those_of_the_generation_time(run_django, migrated_prototype):
    run_django(REPORT + r'''
tl = make_account(owner, "Nakit", "TRY", "200", noon(11, 1)); flow(tl, "add", "50", noon(12, 5))
item = goal_for(tl); closed = goal_for(name="Eski"); close_goal(owner, goal_id=closed.pk, expected_version=1, clock=WHEN)
make_account(other, "Yabancı", "TRY", "9", noon(11, 1)); goal_for(name="Başkasının", who=other)
report = make().report
shown = goal_list(owner, overview=recorded_accounts(owner, clock=WHEN))["active"]
assert report.payload["goals"] == [goal | {"target_date": "2027-06-01"} for goal in shown] and shown[0]["progress"]["percent"] == "%50.0"
assert report.payload["wealth"]["subtotal_minor"] == 20000  # the month end, while the goal counts today's 250
text = words(page(f"/raporlar/{report.pk}/"))
for part in ("%50", "TRY 250.00", "raporun oluşturulduğu an"):
    assert part in text, (part, text)
''')


def test_the_report_leaves_the_profile_out(run_django, migrated_prototype):
    run_django(REPORT + r'''
make_account(owner, "Nakit", "TRY", "200", noon(11, 1))
save_profile(owner, expected_version=0, income="4321", expenses="1234", clock=noon(11, 5))  # its review is due
report = make().report
assert "profile" not in report.payload and report.payload["warnings"] == []
main = page(f"/raporlar/{report.pk}/").split("<main", 1)[1]
assert "Profil" not in main and "4,321" not in main
# A report that was saved with the estimates still opens, without them.
old = MonthlyReport.objects.get(); old.pk, old.supersedes_id = None, report.pk
old.payload["profile"] = {"income_minor": 432100, "expenses_minor": None, "surplus_minor": None, "reviewed_on": "2026-11-05"}
old.save(force_insert=True)
assert "4,321" not in page(f"/raporlar/{old.pk}/")
''')


def test_the_most_complete_goal_is_shown_first_and_the_others_are_folded(run_django, migrated_prototype):
    run_django(REPORT + r'''
def goals_part(report):
    html = page(f"/raporlar/{report.pk}/").split('aria-labelledby="goals-heading"', 1)[1].split("</section>", 1)[0]
    shown, _, folded = html.partition("<details")
    return html, re.findall(r"<h3>([^<]+?) *<", shown), re.findall(r"<h3>([^<]+?) *<", folded)
def funded(name, amount, **kw):
    return goal_for(make_account(owner, name + " hesabı", "TRY", amount, noon(11, 1)), name=name, **kw)
empty = make_account(owner, "Boş hesap", "TRY", "0", noon(11, 1))
report = make().report
assert goals_part(report)[1:] == ([], [])
funded("Az", "50")                                        # 10 %
report = make(report.pk).report
html, shown, folded = goals_part(report)
assert (shown, folded) == (["Az"], []) and "<details" not in html  # one goal needs no list to open
late = funded("Geç", "450"); goal_for(name="Bağsız")       # 90 % but overdue; no account, so no percentage
goal_for(empty, name="Sıfır")                             # a known 0 % comes before an unknown one
funded("Dolu", "600"); funded("Yarım", "250")             # reached; 50 %
done = funded("Geç ama dolu", "505")                      # reached too, so its past date does not make it overdue
later = funded("Çok geç", "100")                          # 20 % and overdue
Goal.objects.filter(pk__in=[late.pk, done.pk, later.pk]).update(target_date=d(12, 1))
report = make(report.pk).report
html, shown, folded = goals_part(report)
assert shown == ["Geç ama dolu"]  # a reached goal has 100.0 %, however much it holds; the nearer date comes first
assert folded == ["Dolu", "Yarım", "Az", "Sıfır", "Bağsız", "Geç", "Çok geç"], folded
assert "Diğer hedefler (7)" in html and not re.search(r"<details[^>]* open", html)
# Only overdue goals: the most complete of them is still shown.
for goal in Goal.objects.exclude(pk__in=[late.pk, later.pk]):
    close_goal(owner, goal_id=goal.pk, expected_version=goal.version, clock=WHEN)
assert goals_part(make(report.pk).report)[1:] == (["Geç"], ["Çok geç"])
''')


def test_reports_are_private_to_their_owner(run_django, migrated_prototype):
    run_django(REPORT + r'''
make_account(owner, "Gizli hesap", "TRY", "777", noon(11, 1)); make_account(other, "B", "TRY", "5", noon(11, 1))
mine = make().report
stranger = signed_in(other)
assert stranger.get(f"/raporlar/{mine.pk}/").status_code == web.get("/raporlar/999999/").status_code == 404
assert web.get(f"/raporlar/{2**70}/").status_code == 404
rejects(lambda: report_detail(other, mine.pk), code="not_found")
with now_is(WHEN):
    html = page("/raporlar/", c=stranger)
    assert "777" not in html and f"/raporlar/{mine.pk}/" not in html and 'name="expected_latest_id" value="0"' in html
    assert send(mine.pk, c=stranger).status_code == 200  # another User's id counts as unknown
    assert not MonthlyReport.objects.filter(owner=other).exists()
theirs = make(who=other).report
assert "Gizli" not in str(theirs.payload) and theirs.supersedes_id is None
assert [r["id"] for r in report_detail(other, theirs.pk)["revisions"]] == [theirs.pk]  # the same month of two Users
assert [r["revisions"] for r in report_list(other, clock=WHEN)["reports"]] == [1]
staff = User.objects.create_user("staff@example.invalid", password, is_staff=True)
for call in (lambda: make(who=staff), lambda: report_list(staff), lambda: report_detail(staff, mine.pk)):
    rejects(call, exc=PermissionDenied)
with patch.object(reports, "_resolve_for_read", side_effect=AssertionError("ran for an Admin")):  # it refuses staff as well
    rejects(lambda: make(who=staff), exc=PermissionDenied)
''')


def test_the_list_marks_a_partial_total(run_django, migrated_prototype):
    run_django(REPORT + r'''
make_account(owner, "Nakit", "TRY", "10", noon(11, 1)); make_account(owner, "Euro", "EUR", "5", noon(11, 1))  # no price
make_account(other, "Nakit", "TRY", "10", noon(11, 1))
make(); make(who=other)
with now_is(WHEN):
    partial, complete = words(page("/raporlar/")), words(page("/raporlar/", c=signed_in(other)))
assert "TRY 10.00" in partial and "Eksik: 1" in partial, partial
assert "TRY 10.00" in complete and "Eksik" not in complete, complete
''')


def test_a_report_saved_while_the_list_is_read(run_django, migrated_prototype):
    run_django(REPORT + r'''
from django.db import connection
make_account(owner, "Nakit", "TRY", "10", noon(11, 1))
saved = []
def after_the_first_read(execute, sql, params, many, context):
    result = execute(sql, params, many, context)
    if 'FROM "django_app_monthlyreport"' in sql and not saved:
        saved.append(None)  # the queries of make() come here too
        saved[0] = make().report.pk
    return result
with now_is(WHEN), connection.execute_wrapper(after_the_first_read):
    page("/raporlar/")
assert saved == [MonthlyReport.objects.get().pk]
again = make(saved[0]).report.pk
assert [(r["id"], r["revisions"]) for r in report_list(owner, clock=WHEN)["reports"]] == [(again, 2)]
''')


def test_reading_pages_change_nothing(run_django, migrated_prototype):
    run_django(REPORT + r'''
from django.apps import apps
make_account(owner, "Euro", "EUR", "10", noon(11, 1))
report = make().report
def state():  # a visit renews the session and nothing else
    return {m: list(m.objects.order_by("pk").values()) for m in apps.get_models() if m.__name__ != "Session"}
before = state()
with override_settings(PRICE_PROVIDER="frankfurter"), now_is(noon(12, 15)), \
     patch("finance_tracker.django_app.price_provider.fetch_rates", side_effect=AssertionError("price request")):
    page("/raporlar/"); page(f"/raporlar/{report.pk}/")
    assert state() == before
    assert send(report.pk).status_code == 302  # making one asks for no price either
assert MonthlyReport.objects.count() == 2
''')


def test_unsupported_settings_refuse_a_new_report_only(run_django, migrated_prototype):
    run_django(REPORT + r'''
make_account(owner, "Nakit", "TRY", "1000", noon(11, 1))
report = make().report
for change in ({"reporting_currency": "GBP"}, {"reporting_currency": "KWD", "minor_unit_scale": 3}):
    UserSettings.objects.filter(owner=owner).update(**change)
    assert "Rapor oluşturulmadı" in str(rejects(lambda: make(report.pk), code="invalid"))
    with now_is(WHEN):
        html = page("/raporlar/")
        assert "Para birimi desteklenmediği için" in words(html) and "/raporlar/olustur/" not in html and f'href="/raporlar/{report.pk}/"' in html
        response = send(report.pk)
        assert response.status_code == 200 and "Rapor oluşturulmadı" in words(response.content.decode())
    assert "TRY 1,000.00" in words(page(f"/raporlar/{report.pk}/"))
assert MonthlyReport.objects.count() == 1
''')


def test_names_are_escaped_on_the_report(run_django, migrated_prototype):
    run_django(REPORT + r'''
tl = make_account(owner, "<b>Ana</b>", "TRY", "10", noon(11, 1)); flow(tl, "add", "1", noon(11, 2)); goal_for(tl, name="<i>Ev</i>")
euro = make_account(owner, "<u>Euro</u>", "EUR", "10", noon(11, 1))
html = page(f"/raporlar/{make().report.pk}/")
assert "&lt;b&gt;Ana" in html and "&lt;i&gt;Ev" in html and "&lt;u&gt;Euro" in html
assert not re.search(r"<b>|<i>|<u>", html) and " style=" not in html
''')
