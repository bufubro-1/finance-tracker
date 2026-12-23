"""TASK-007B: one User downloads their own records as a ZIP of CSV files (TC-031, export part of TC-058, SQLite)."""

from test_goals import WEB

EXPORT = WEB + r'''
import csv, io, json, sys, zipfile
from datetime import time
from unittest.mock import patch
from django.apps import apps
from django.db import OperationalError
from django.db.models import CharField
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from finance_tracker.django_app import exports
from finance_tracker.django_app.exports import EXPORTS, NOT_EXPORTED, export_archive
from finance_tracker.django_app.financial_profile import save_profile
from finance_tracker.django_app.identity.models import Invitation
from finance_tracker.django_app.models import (
    BalanceObservation, FinancialProfile, MonthlyReport, MovementConfirmation, PriceObservation, RecurringFlow,
    RecurringOccurrence, SavingsMovement, SnapshotLine)
from finance_tracker.django_app.reports import generate_report
from finance_tracker.django_app.schedule import run_due_reports, save_schedule
from finance_tracker.django_app.services import compare_snapshots, confirm_interval, resolve_due_occurrences, undo_money_flow
URL = "/profil/disa-aktar/"
NEXT = at(2026, 12, 21)  # a Monday, one day after CLOCK
def texts(data):
    with zipfile.ZipFile(io.BytesIO(data)) as bundle:
        assert bundle.testzip() is None
        return {name: bundle.read(name).decode("utf-8") for name in bundle.namelist()}
def tables(who=owner, clock=NEXT):
    return {name: list(csv.DictReader(io.StringIO(text.removeprefix("\ufeff"), newline="")))
            for name, text in texts(export_archive(who, clock=clock)).items()}
def column(rows, name):
    return [row[name] for row in rows]
def everything(who):
    """At least one row for every file: a corrected price, an undone and an automatic flow, two points, one confirmation,
    one report and the schedule that found it."""
    set_reporting_currency(who, "USD")
    cash, gold = account(who, "Nakit", "100.00"), account(who, "Altın", "0.12345678", "gold")
    asset = Asset.objects.get(owner=who, kind="gold")
    first = record_price(who, asset_id=asset.pk, expected_latest_id=0, unit_price="150.25", effective_date=CLOCK().date(),
                         submission_key=uuid4(), clock=CLOCK).price
    record_price(who, asset_id=asset.pk, expected_latest_id=first.pk, unit_price="151.12345678",
                 effective_date=CLOCK().date(), submission_key=uuid4(), clock=CLOCK)
    added = record_money_flow(who, account_id=cash.pk, expected_version=1, direction="add", amount="7.00",
                              submission_key=uuid4(), clock=CLOCK)
    undo_money_flow(who, movement_id=added.movement.pk, expected_version=2, submission_key=uuid4(), clock=CLOCK)
    create_recurring_flow(who, account_id=cash.pk, name="Haftalık", direction="add", amount="25.00", weekday=1,
                          month_day=None, start_date=CLOCK().date(), submission_key=uuid4(), clock=CLOCK)
    capture_snapshots(who, clock=CLOCK)
    resolve_due_occurrences(who, clock=NEXT)
    capture_snapshots(who, clock=NEXT)
    interval = {"start": CLOCK().date(), "end": NEXT().date(), "clock": NEXT}
    confirm_interval(who, expected_digest=compare_snapshots(who, **interval)["digest"], **interval)
    link(goal(who).goal, cash, who=who)
    save_profile(who, expected_version=0, income="1000.00", expenses="", clock=NEXT)
    generate_report(who, period_start=date(2026, 11, 1), expected_latest_id=0, clock=NEXT)
    save_schedule(who, expected_version=0, enabled=True, month_day=21, at=time(9, 30), clock=CLOCK)
    assert run_due_reports(clock=NEXT)["done"] == 1
    return cash, gold
def state():
    return {model: list(model.objects.order_by("pk").values()) for model in apps.get_models()}
'''


def test_archive_holds_only_the_owners_rows(run_django, migrated_prototype):
    run_django(EXPORT + r'''
everything(owner); everything(other)  # the same names and amounts, so only the ids tell the two apart
files = {who: tables(who) for who in (owner, other)}
assert list(files[owner]) == list(EXPORTS) and len(EXPORTS) == 18
for name, (model, columns) in EXPORTS.items():
    for who in (owner, other):
        rows = files[who][name]
        assert rows and list(rows[0]) == list(columns), name
        assert column(rows, "id") == [str(pk) for pk in model.objects.filter(owner=who).order_by("pk").values_list("pk", flat=True)], name
# Every id that points to a row of another file finds it in the same archive.
TARGETS = {"hesap_id": "hesaplar.csv", "karsi_hesap_id": "hesaplar.csv", "varlik_id": "varliklar.csv", "akis_id": "tekrarlayan_akislar.csv",
           "hedef_id": "hedefler.csv", "nokta_id": "gecmis_noktalari.csv", "baslangic_nokta_id": "gecmis_noktalari.csv",
           "bitis_nokta_id": "gecmis_noktalari.csv", "bakiye_id": "bakiyeler.csv", "miktar_id": "miktarlar.csv", "fiyat_id": "fiyatlar.csv", "rapor_id": "raporlar.csv"}
for who in (owner, other):
    seen = set()
    for name, rows in files[who].items():
        ids = set(column(rows, "id"))
        for row in rows:
            for header, value in row.items():
                if header == "onceki_kayit_id":
                    assert not value or value in ids, (name, header)
                elif header.endswith("_id") and header in TARGETS and value:
                    seen.add(header)
                    assert value in column(files[who][TARGETS[header]], "id"), (name, header)
    assert seen == set(TARGETS) - {"karsi_hesap_id"}
staff = User.objects.create_user("s@example.invalid", "x", is_staff=True)
rejects(lambda: export_archive(staff), exc=PermissionDenied)
with patch("finance_tracker.django_app.exports._resolve_for_read", return_value=True):  # it refuses staff as well
    rejects(lambda: export_archive(staff), exc=PermissionDenied)
''')


def test_no_secret_or_replay_field_is_exported(run_django, migrated_prototype):
    run_django(EXPORT + r'''
everything(owner)
Invitation.objects.create(email=owner.email, token_hash="c" * 64, created_at=CLOCK(), expires_at=NEXT(), accepted_user=owner)
owner.refresh_from_db()
secret = {owner.email, owner.password, client.cookies["sessionid"].value, "c" * 64}
for model in (UpdateBatch, RecurringFlow, Goal):
    for key, fingerprint in model.objects.values_list("submission_key", "fingerprint"):
        secret |= {str(key), key.hex, fingerprint}
for model in (WealthSnapshot, MovementConfirmation):
    secret |= set(model.objects.values_list("source_digest", flat=True))
assert len(secret) > 20 and all(secret)
content = "\n".join(texts(client.get(URL).content).values())
assert "Haftalık" in content and not [value for value in secret if value in content]
''')


def test_amounts_are_exact_and_plain(run_django, migrated_prototype):
    run_django(EXPORT + r'''
from decimal import Decimal
from finance_tracker.django_app.exports import _money
cash, gold = everything(owner)
BalanceObservation.objects.filter(supersedes=None, effective_date=CLOCK().date()).update(cash_minor=2**63 - 1)
WIDE = "999999999999999999999999999999.00000001"
HoldingObservation.objects.update(quantity=Decimal(WIDE))
files = tables()
assert files["bakiyeler.csv"][0]["tutar"] == "92233720368547758.07" and files["bakiyeler.csv"][0]["birim"] == "USD"
assert files["bakiyeler.csv"][-1]["tutar"] == "125.00"  # 100 + 7 - 7 + the automatic 25
assert column(files["miktarlar.csv"], "miktar") == [WIDE]
assert column(files["fiyatlar.csv"], "birim_fiyat") == ["150.25", "151.12345678"]
assert column(files["hareketler.csv"], "miktar") == ["7", "25"] and column(files["hareketler.csv"], "birim") == ["USD", "USD"]
line = next(row for row in files["gecmis_satirlari.csv"] if row["varlik_id"])
assert (line["miktar"], line["birim_fiyat"], line["deger"]) == ("0.12345678", "151.12345678", "18.66")  # 0.12345678 x 151.12345678 = 18.657...
assert files["hedefler.csv"][0]["hedef_tutar"] == "500.00" and files["profil.csv"][0]["aylik_gelir"] == "1000.00"
assert files["ayarlar.csv"] == [{"id": files["ayarlar.csv"][0]["id"], "raporlama_para_birimi": "USD", "ondalik_basamak": "2", "saat_dilimi": "Europe/Istanbul"}]
assert files["hesaplar.csv"][0]["olusturma_zamani"] == "2026-12-20T12:00:00+00:00" and files["hareketler.csv"][0]["tarih"] == "2026-12-20"
# Each amount has the scale of its own row: the account's unit, the saved point, or the settings.
UserSettings.objects.update(reporting_currency="KWD", minor_unit_scale=3)
WealthSnapshot.objects.update(minor_unit_scale=0)
files = tables()
assert files["bakiyeler.csv"][-1]["tutar"] == "125.00" and files["hedefler.csv"][0]["hedef_tutar"] == "50.000"
assert files["profil.csv"][0]["aylik_gelir"] == "100.000"
assert next(row for row in files["gecmis_satirlari.csv"] if row["varlik_id"])["deger"] == "1866"
assert files["gecmis_noktalari.csv"][0]["ara_toplam"] == "11866"
assert (_money(-20050, 2), _money(-5, 2), _money(0, 2), _money(5, "JPY"), _money(None, 2)) == ("-200.50", "-0.05", "0.00", "5", "")
''')


def test_unknown_stays_an_empty_cell(run_django, migrated_prototype):
    run_django(EXPORT + r'''
account(name="Euro", unit="EUR", amount="10")  # no price, so no value
capture_snapshots(owner, clock=CLOCK)
save_profile(owner, expected_version=0, income="0", expenses="", clock=CLOCK)
files = tables(clock=CLOCK)
line, = files["gecmis_satirlari.csv"]
assert (line["miktar"], line["birim_fiyat"], line["fiyat_tarihi"], line["fiyat_id"], line["deger"], line["sorun"]) == ("10", "", "", "", "", "missing_price")
assert files["gecmis_noktalari.csv"][0]["ara_toplam"] == "" and files["gecmis_noktalari.csv"][0]["bilinmeyen_sayisi"] == "1"
assert (files["profil.csv"][0]["aylik_gelir"], files["profil.csv"][0]["aylik_gider"]) == ("0.00", "")
assert "None" not in "".join(texts(export_archive(owner, clock=CLOCK)).values())
# The next day a known balance of 0 joins the unknown one: that zero is real, and the day before stays unknown.
account(name="Boş", amount="0")
capture_snapshots(owner, clock=NEXT)
def points():
    return [(row["tarih"], row["ara_toplam"], row["bilinmeyen_sayisi"]) for row in tables()["gecmis_noktalari.csv"]]
assert points() == [("2026-12-20", "", "1"), ("2026-12-21", "0.00", "1")], points()
WealthSnapshot.objects.update(subtotal_minor=None)  # above the limit, with a known value
assert points() == [("2026-12-20", "", "1"), ("2026-12-21", "", "1")], points()
''')


def test_the_schedule_and_its_results_are_readable(run_django, migrated_prototype):
    run_django(EXPORT + r'''
from finance_tracker.django_app.models import JobOccurrence, ReportSchedule
everything(owner)
plan, = tables()["rapor_zamanlama.csv"]; job, = tables()["zamanlanmis_isler.csv"]
assert {name: plan[name] for name in plan if name != "id"} == {
    "etkin": "evet", "ayin_gunu": "21", "saat": "09:30:00", "bu_zamandan_sonra": "2026-12-20T12:00:00+00:00", "duraklatilma_zamani": ""}
assert {name: job[name] for name in job if name != "id"} == {
    "tur": "report", "donem_baslangici": "2026-11-01", "vade_zamani": "2026-12-21T06:30:00+00:00", "durum": "done",
    "rapor_id": str(MonthlyReport.objects.get().pk), "deneme_sayisi": "0", "son_deneme_zamani": "", "sonuc_zamani": "2026-12-21T12:00:00+00:00"}
JobOccurrence.objects.create(owner=owner, kind="reminder", period_start=date(2026, 12, 1), due_at=CLOCK(), status="failed", attempts=2, claimed_at=CLOCK(), resolved_at=NEXT())
_, reminder = tables()["zamanlanmis_isler.csv"]
assert (reminder["tur"], reminder["durum"], reminder["deneme_sayisi"], reminder["son_deneme_zamani"], reminder["rapor_id"]) == ("reminder", "failed", "2", "2026-12-20T12:00:00+00:00", "")
JobOccurrence.objects.filter(kind="reminder").delete()
JobOccurrence.objects.update(status="failed", report=None); ReportSchedule.objects.update(enabled=False, paused_at=NEXT())
plan, = tables()["rapor_zamanlama.csv"]; job, = tables()["zamanlanmis_isler.csv"]
assert (plan["etkin"], plan["duraklatilma_zamani"], job["durum"], job["rapor_id"]) == ("hayir", "2026-12-21T12:00:00+00:00", "failed", "")
''')


def test_a_stale_price_is_marked_in_words(run_django, migrated_prototype):
    run_django(EXPORT + r'''
everything(owner)  # the gold price is of 20 December, so it is old on the 30th but not before
capture_snapshots(owner, clock=at(2026, 12, 30))
marks = {(row["tarih"], bool(row["varlik_id"])): row["eski_fiyat"] for row in tables()["gecmis_satirlari.csv"]}
assert (marks["2026-12-20", True], marks["2026-12-30", True], marks["2026-12-30", False]) == ("hayir", "evet", "hayir"), marks
''')


def test_formula_text_is_neutralised_in_every_text_column(run_django, migrated_prototype):
    run_django(EXPORT + r'''
cash, gold = everything(owner)
batch = UpdateBatch.objects.first()
SavingsMovement.objects.create(owner=owner, account=cash, counter_account=gold, batch=batch, kind="internal_out", amount="1",
                               effective_date=CLOCK().date(), recorded_at=CLOCK())
WRITTEN = [(Account, "name"), (BalanceObservation, "reason"), (HoldingObservation, "reason"), (PriceObservation, "reason"),
           (RecurringFlow, "name"), (RecurringOccurrence, "name"), (Goal, "name"), (SnapshotLine, "account_name")]
SHOWN = {("hesaplar.csv", "ad"), ("bakiyeler.csv", "hesap_adi"), ("bakiyeler.csv", "neden"), ("miktarlar.csv", "hesap_adi"),
         ("miktarlar.csv", "neden"), ("fiyatlar.csv", "neden"), ("hareketler.csv", "hesap_adi"), ("hareketler.csv", "karsi_hesap_adi"),
         ("tekrarlayan_akislar.csv", "ad"), ("tekrarlayan_akislar.csv", "hesap_adi"), ("akis_sonuclari.csv", "akis_adi"),
         ("akis_sonuclari.csv", "hesap_adi"), ("hedefler.csv", "ad"), ("hedef_baglari.csv", "hedef_adi"),
         ("hedef_baglari.csv", "hesap_adi"), ("gecmis_satirlari.csv", "hesap_adi")}
def exported(text):
    for model, name in WRITTEN:
        model.objects.update(**{name: text})
    return tables()
def places(files, cell):
    return {(name, header) for name, rows in files.items() for row in rows for header, value in row.items() if value == cell}
def split_by_semicolon():
    """The cells of a spreadsheet whose list separator is the semicolon, as in Turkish, when the file is double-clicked."""
    return [cell for text in texts(export_archive(owner, clock=NEXT)).values()
            for row in csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), delimiter=";") for cell in row]
PROTECTED = {text: "'" + text for text in (
    "=1+1", "+1", "-1", "@SUM(1)", " =1", "\u00a0=1", "＝1", "＋1", "－1", "＠A1", "\tx", "\rx", '=HYPERLINK("http://x.invalid","a")')}
PROTECTED |= {
    "\n=1": "'\n'=1", "x;=1+1;y": "x;'=1+1;y", "x; +1": "x;' +1", "x\n=1+1": "x\n'=1+1", "x\r\n\t@A1": "x\r\n'\t@A1", "x\r-1": "x\r'-1",
    "=1;＝2": "'=1;'＝2", "a, b;-1": "a, b;'-1", 'x;"=1+1"': "x;'\"=1+1\"",  # after ; the doubled quotes read as an empty quoted part
}
for text, protected in PROTECTED.items():
    files = exported(text)
    assert places(files, protected) == SHOWN and not places(files, text), text
    assert not [cell for cell in split_by_semicolon() if re.match(r"\s*[=+\-@＝＋－＠]", cell)], text
# Ordinary text is untouched, and separators, quotes and line ends come back as they were.
for text in ("Ana, hesap", 'Tırnak " ve \' işareti', "iki\nsatır", "iki\r\nsatır", "a=1", "Ev - 2", "12.05", "a-b", "a; b", "x=y", "a;b=c", 'a; "b"', "a;\r\nb", ""):
    assert not text or places(exported(text), text) == SHOWN, text
# The free text above is all there is: every other text column holds codes the database limits.
HIDDEN = {"normalized_name", "fingerprint", "source_digest"}
CODES = {"kind", "unit", "origin", "currency", "source", "direction", "status", "failure_code", "issue", "reporting_currency", "timezone"}
free = {(model, field.name) for model, _ in EXPORTS.values() for field in model._meta.concrete_fields
        if isinstance(field, CharField) and field.name not in CODES | HIDDEN}
assert free == set(WRITTEN)
''')


def test_corrected_and_undone_rows_carry_their_state(run_django, migrated_prototype):
    run_django(EXPORT + r'''
cash, gold = everything(owner)
files = tables()
assert column(files["fiyatlar.csv"], "durum") == ["eski_surum", "gecerli"]
assert files["fiyatlar.csv"][1]["onceki_kayit_id"] == files["fiyatlar.csv"][0]["id"]
assert column(files["bakiyeler.csv"], "durum") == ["eski_surum", "eski_surum", "gecerli", "gecerli"]
assert column(files["bakiyeler.csv"], "tutar") == ["100.00", "107.00", "100.00", "125.00"]
assert column(files["hareketler.csv"], "durum") == ["geri_alindi", "gecerli"]
assert column(files["hareketler.csv"], "geri_alinma_zamani") == ["2026-12-20T12:00:00+00:00", ""]
assert column(files["akis_sonuclari.csv"], "durum") == ["posted"]
assert files["akis_sonuclari.csv"][0]["islem_id"] == files["hareketler.csv"][1]["islem_id"] == files["bakiyeler.csv"][3]["islem_id"]
assert column(files["miktarlar.csv"], "durum") == ["gecerli"] and column(files["gecmis_noktalari.csv"], "durum") == ["gecerli", "gecerli"]
assert (files["hesaplar.csv"][0]["durum"], files["tekrarlayan_akislar.csv"][0]["durum"], files["hedefler.csv"][0]["durum"],
        files["hedef_baglari.csv"][0]["durum"]) == ("etkin", "etkin", "etkin", "etkin")
archive(cash); archive(gold)
RecurringFlow.objects.update(stopped_at=NEXT())
item = Goal.objects.get(); link(item); close_goal(owner, goal_id=item.pk, expected_version=row(item.pk)["version"], clock=NEXT)
WealthSnapshot.objects.create(**{name: value for name, value in WealthSnapshot.objects.filter(as_of_date=NEXT().date()).values(
    "owner_id", "as_of_date", "generated_at", "currency", "minor_unit_scale", "calculation_version", "subtotal_minor", "unknown_count",
    "stale_count", "source_digest").get().items()}, supersedes=WealthSnapshot.objects.get(as_of_date=NEXT().date()))
files = tables()
assert column(files["hesaplar.csv"], "durum") == ["arsivli", "arsivli"] and all(column(files["hesaplar.csv"], "arsivlenme_zamani"))
assert column(files["tekrarlayan_akislar.csv"], "durum") == ["durduruldu"] and column(files["hedefler.csv"], "durum") == ["kapandi"]
assert column(files["hedef_baglari.csv"], "durum") == ["kaldirildi"]
assert column(files["gecmis_noktalari.csv"], "durum") == ["gecerli", "eski_surum", "gecerli"]
''')


def test_every_owned_model_is_exported_or_listed_with_a_reason(run_django, migrated_prototype):
    run_django(EXPORT + r'''
own = {model for model in apps.get_models() if model.__module__.startswith("finance_tracker.")}
exported = [model for model, _ in EXPORTS.values()]
assert len(exported) == len(set(exported)) and set(exported).isdisjoint(NOT_EXPORTED)
missing = own ^ (set(exported) | set(NOT_EXPORTED))
assert not missing, f"Add to EXPORTS, or to NOT_EXPORTED with a reason: {missing}"
assert all(isinstance(reason, str) and len(reason) > 20 for reason in NOT_EXPORTED.values())
# The same for each column: a new field is exported or named here.
LEFT_OUT = {"owner", "normalized_name", "version", "submission_key", "fingerprint", "source_digest", "prices_checked_at", "prices_succeeded_at"}
for name, (model, columns) in EXPORTS.items():
    used = {path.split("__")[0] for source in columns.values() for path in ([source] if isinstance(source, str) else source[1:])
            if isinstance(path, str)}  # an expression exports no field
    kept = {field.name for field in model._meta.concrete_fields if not used & {field.name, field.attname, "pk" if field.primary_key else field.name}}
    assert kept <= LEFT_OUT, (name, kept - LEFT_OUT)
    assert name.isascii() and all(re.fullmatch(r"[a-z_]+", header) for header in columns), name
''')


def test_export_changes_nothing(run_django, migrated_prototype):
    run_django(EXPORT + r'''
cash, gold = everything(owner)
set_account_archived(owner, account_id=gold.pk, expected_version=1, archived=True, clock=NEXT)
def web_state():  # a visit renews the session and nothing else
    return {model: rows for model, rows in state().items() if model.__name__ != "Session"}
before = web_state()
with override_settings(PRICE_PROVIDER="frankfurter"), \
     patch("finance_tracker.django_app.price_provider.fetch_rates", side_effect=AssertionError("price request")):
    later = at(2026, 12, 22)
    assert texts(export_archive(owner, clock=later)) == texts(export_archive(owner, clock=later))
    assert web_state() == before  # no point of history for the new day either
    # A flow that is due is posted first, so the files show the same balance as the pages.
    assert column(tables(clock=at(2026, 12, 28))["akis_sonuclari.csv"], "vade_tarihi") == ["2026-12-21", "2026-12-28"]
    assert WealthSnapshot.objects.count() == 2
''')


def test_the_number_of_queries_does_not_grow_with_the_rows(run_django, migrated_prototype):
    run_django(EXPORT + r'''
cash, gold = everything(owner)
def queries():
    with CaptureQueriesContext(connection) as seen:
        export_archive(owner, clock=NEXT)
    return len(seen)
def row_version(acc):
    return Account.objects.get(pk=acc.pk).version
few = queries()
for n in range(5):
    record_money_flow(owner, account_id=cash.pk, expected_version=row_version(cash), direction="add", amount="1.00",
                      submission_key=uuid4(), clock=NEXT)
    account(name=f"Hesap {n}")
capture_snapshots(owner, clock=NEXT)
assert queries() == few and few < 30, few
''')


def test_download_response_and_section_on_every_state_of_the_page(run_django, migrated_prototype):
    run_django(EXPORT + r'''
def section(html):
    part, = re.findall(r'<section[^>]*aria-labelledby="export-heading".*?</section>', html, re.S)
    assert re.search(r'<a class="button" href="/profil/disa-aktar/#indirme-hatasi">', part), part
    assert "Yedek değildir, geri yüklenemez." in part and "Excel" in part and "kayıtlı raporlarınız" in part and "rapor zamanlamanız" in part
    return part
def downloaded():
    response = client.get(URL)
    assert response.status_code == 200 and response["Content-Type"] == "application/zip"
    assert "no-store" in response["Cache-Control"]
    files = texts(response.content)
    assert list(files) == list(EXPORTS) and all(text.startswith("\ufeff") for text in files.values())
    return response, {name: len(text.splitlines()) - 1 for name, text in files.items()}
# Without settings, then without an account.
assert 'role="alert"' not in section(page("/profil/")) and not any(downloaded()[1].values())
set_reporting_currency(owner, "EUR")
section(page("/profil/")); assert downloaded()[1]["ayarlar.csv"] == 1
account(); section(page("/profil/")); assert downloaded()[1]["hesaplar.csv"] == 1
UserSettings.objects.update(reporting_currency="GBP")
section(page("/profil/")); assert downloaded()[1]["bakiyeler.csv"] + downloaded()[1]["miktarlar.csv"] == 1
# The file carries the owner's local day: 22:30 UTC is already the next day in Istanbul.
with patch("finance_tracker.django_app.views.utc_now", side_effect=at(2026, 12, 31, 22, 30)):
    assert downloaded()[0]["Content-Disposition"] == 'attachment; filename="finance-tracker-2027-01-01.zip"'
assert client.post(URL).status_code == 405
anonymous = Client(HTTP_HOST="127.0.0.1")
assert anonymous.get(URL).url.startswith("/login/")
owner.is_active = False; owner.save()
assert client.get(URL).status_code == 302  # suspended: the session no longer signs in
''')


def test_a_busy_database_gives_an_error_page_and_never_a_partial_file(run_django, migrated_prototype):
    run_django(EXPORT + r'''
everything(owner)
def refused():
    response = client.get(URL)
    html = response.content.decode()
    assert response.status_code == 503 and response["Content-Type"].startswith("text/html") and "Content-Disposition" not in response
    assert "no-store" in response["Cache-Control"]
    assert re.search(r'id="indirme-hatasi" role="alert" tabindex="-1"><p>Veritabanı meşgul', html) and "<h1>Profil</h1>" in html
    assert "locked" not in html
locked = OperationalError("database is locked")
with patch("finance_tracker.django_app.services.resolve_due_occurrences", side_effect=UpdateError("x", "busy")):
    refused()
with patch("finance_tracker.django_app.exports.coherent_read", side_effect=locked):
    refused()
# Busy at the last file, when the others are already written.
model, _ = list(EXPORTS.values())[-1]
with patch.object(model.objects, "filter", side_effect=locked):
    refused()
# Any other fault is not hidden behind "busy".
with patch.object(model.objects, "filter", side_effect=OperationalError("no such table")):
    rejects(lambda: export_archive(owner, clock=NEXT), exc=OperationalError)
assert client.get(URL).status_code == 200
''')


def test_no_route_reaches_the_operator_backup(run_django, migrated_prototype):
    from test_admin import ADMIN_SETUP
    run_django(ADMIN_SETUP + r'''
import sys
assert as_member.get("/profil/disa-aktar/").status_code == 200 and as_admin.get("/profil/disa-aktar/").status_code == 403
for word in ("yedek", "backup", "recovery", "restore"):
    assert not [p.name for p in get_resolver().url_patterns if word in f"{p.name} {p.pattern}"], word
assert "finance_tracker.django_app.recovery" not in sys.modules  # the web process never loads it
''')


def test_reports_are_exported_whole_as_json(run_django, migrated_prototype):
    run_django(EXPORT + r'''
set_reporting_currency(owner, "USD")
JANUARY = at(2027, 1, 5)
NAME = 'x;=1+1; "+2'  # formulas after a separator, also behind a quote
cash = account(name=NAME, amount="100.05"); link(goal(name="=2+3").goal, cash)
account(name="Dosya\\yolu", unit="EUR", amount="3")
first = generate_report(owner, period_start=date(2026, 12, 1), expected_latest_id=0, clock=JANUARY).report
generate_report(owner, period_start=date(2026, 12, 1), expected_latest_id=first.pk, clock=JANUARY)
old, new = tables(clock=JANUARY)["raporlar.csv"]
assert {name: value for name, value in old.items() if name != "icerik"} == {
    "id": str(first.pk), "donem_baslangici": "2026-12-01", "donem_sonu": "2026-12-31", "para_birimi": "USD", "ondalik_basamak": "2",
    "hesaplama_surumu": "1", "durum": "eski_surum", "onceki_kayit_id": "", "nokta_id": str(first.wealth_snapshot_id or ""),
    "olusturma_zamani": "2027-01-05T12:00:00+00:00"}
assert (new["durum"], new["onceki_kayit_id"]) == ("gecerli", str(first.pk))
plain = json.dumps(first.payload, ensure_ascii=False, sort_keys=True)
assert "Ay sonu fiyatı" in old["icerik"] and old["icerik"] != plain  # readable Turkish, and one name needed the protection
content = json.loads(old["icerik"])  # an added ' stays inside a text, so the structure survives
assert content["wealth"]["lines"][0]["account"] == 'x;\'=1+1; "+2'
assert content["wealth"]["subtotal_minor"] == 10005 and content["goals"][0]["name"] == "=2+3" and content.keys() == first.payload.keys()
assert content["wealth"]["lines"][1]["account"] == "Dosya\\yolu"
assert not [cell for text in texts(export_archive(owner, clock=JANUARY)).values()
            for row in csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), delimiter=";")
            for cell in row if re.match(r"\s*[=+\-@＝＋－＠]", cell)]
''')
