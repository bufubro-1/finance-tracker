"""One User's own records as a ZIP of CSV files (FR-031): a copy to read elsewhere, never a backup."""

import csv
from datetime import date
from decimal import Decimal
import io
import json
import re
import zipfile

from django.db import OperationalError

from finance_tracker.finance_rules import currency_scale

from .account_rules import quantity_text
from .identity.models import AdminCredential, AdminEnrollmentCode, AuthThrottle, Invitation, User
from .models import (
    Account, Asset, BalanceObservation, FinancialProfile, Goal, GoalAccountLink, HoldingObservation, JobOccurrence,
    MonthlyReport, MovementConfirmation, Notification, PriceObservation, RecurringFlow, RecurringOccurrence,
    ReportSchedule, SavingsMovement, SnapshotLine, UpdateBatch, UserSettings, WealthSnapshot,
)
from .services import _HAS_VALUE, UpdateError, _resolve_for_read, coherent_read, require_owner, utc_now

EXPORT_BUSY_MESSAGE = "Veritabanı meşgul olduğu için dosya hazırlanamadı. Biraz sonra yeniden deneyin."
# Each place where a spreadsheet may start to read a formula, full-width signs included: the start of the text and,
# because Excel in Turkish splits a double-clicked file at semicolons and ignores our quotes, after each ; or line end.
_FORMULA = re.compile(r'''^(?=[\t\r\n])|(?:^|(?<=[;\r\n]))(?=(?:[^\S\r\n]|")*[=+\-@＝＋－＠])''')


def _cell(value):
    """Text of a stored value; unknown is an empty cell, and only free text can need the protection."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "evet" if value else "hayir"
    if isinstance(value, Decimal):
        return quantity_text(value)
    if isinstance(value, date):  # datetime too
        return value.isoformat()
    if isinstance(value, str):
        return _FORMULA.sub("'", value)
    return str(value)


def _money(minor, scale):
    """Plain exact amount; scale is the number of decimals or the currency code that sets it."""
    if minor is None:
        return ""
    return format(Decimal(minor).scaleb(-(currency_scale(scale) if isinstance(scale, str) else scale)), "f")


def _subtotal(minor, scale, has_value):
    """A day without any known value is stored as 0 and is unknown, as in services._known_subtotal."""
    return _money(minor if has_value else None, scale)


def _json(value):
    """The protection adds its ' inside a text of the JSON only: no sign can follow a ; between two texts."""
    return _cell(json.dumps(value, ensure_ascii=False, sort_keys=True))


def _state(when_empty, when_set):
    return lambda value: when_empty if value is None else when_set


_revision = _state("gecerli", "eski_surum")
_CURRENCY = "owner__usersettings__reporting_currency"
_SCALE = "owner__usersettings__minor_unit_scale"

# File name -> (model, {header: field path, or (function, *field paths or expressions)}). Every model here has an owner.
EXPORTS = {
    "ayarlar.csv": (UserSettings, {
        "id": "pk", "raporlama_para_birimi": "reporting_currency", "ondalik_basamak": "minor_unit_scale",
        "saat_dilimi": "timezone",
    }),
    "hesaplar.csv": (Account, {
        "id": "pk", "ad": "name", "tur": "kind", "birim": "unit", "durum": (_state("etkin", "arsivli"), "archived_at"),
        "olusturma_zamani": "created_at", "arsivlenme_zamani": "archived_at",
    }),
    "bakiyeler.csv": (BalanceObservation, {
        "id": "pk", "hesap_id": "account_id", "hesap_adi": "account__name", "tarih": "effective_date",
        "tutar": (_money, "cash_minor", "account__unit"), "birim": "account__unit",
        "durum": (_revision, "successor"), "onceki_kayit_id": "supersedes_id", "neden": "reason", "kaynak": "origin",
        "islem_id": "batch_id", "kayit_zamani": "recorded_at",
    }),
    "varliklar.csv": (Asset, {
        "id": "pk", "tur": "kind", "para_birimi": "currency", "altin_birimi": "unit", "ayar": "karat",
    }),
    "miktarlar.csv": (HoldingObservation, {
        "id": "pk", "hesap_id": "account_id", "hesap_adi": "account__name", "varlik_id": "asset_id",
        "tarih": "effective_date", "miktar": "quantity", "birim": "account__unit",
        "durum": (_revision, "successor"), "onceki_kayit_id": "supersedes_id", "neden": "reason", "kaynak": "origin",
        "islem_id": "batch_id", "kayit_zamani": "recorded_at",
    }),
    "fiyatlar.csv": (PriceObservation, {
        "id": "pk", "varlik_id": "asset_id", "varlik_turu": "asset__kind", "varlik_para_birimi": "asset__currency",
        "tarih": "effective_date", "birim_fiyat": "unit_price", "fiyat_para_birimi": _CURRENCY,
        "durum": (_revision, "successor"), "onceki_kayit_id": "supersedes_id", "neden": "reason", "kaynak": "source",
        "islem_id": "batch_id", "kayit_zamani": "recorded_at",
    }),
    "hareketler.csv": (SavingsMovement, {
        "id": "pk", "hesap_id": "account_id", "hesap_adi": "account__name", "tarih": "effective_date", "tur": "kind",
        "miktar": "amount", "birim": "account__unit", "karsi_hesap_id": "counter_account_id",
        "karsi_hesap_adi": "counter_account__name", "durum": (_state("gecerli", "geri_alindi"), "withdrawn_at"),
        "geri_alinma_zamani": "withdrawn_at", "islem_id": "batch_id", "kayit_zamani": "recorded_at",
    }),
    "tekrarlayan_akislar.csv": (RecurringFlow, {
        "id": "pk", "ad": "name", "hesap_id": "account_id", "hesap_adi": "account__name", "yon": "direction",
        "miktar": "amount", "birim": "account__unit", "haftanin_gunu": "weekday", "ayin_gunu": "month_day",
        "baslangic_tarihi": "start_date", "bu_tarihten_sonra": "schedule_after",
        "durum": (_state("etkin", "durduruldu"), "stopped_at"),
        "olusturma_zamani": "created_at", "durdurulma_zamani": "stopped_at",
    }),
    "akis_sonuclari.csv": (RecurringOccurrence, {
        "id": "pk", "akis_id": "flow_id", "akis_adi": "name", "hesap_id": "flow__account_id",
        "hesap_adi": "flow__account__name", "vade_tarihi": "due_date", "yon": "direction", "miktar": "amount",
        "birim": "flow__account__unit", "durum": "status", "hata_kodu": "failure_code",
        "islem_id": "posting_batch_id", "geri_alma_islem_id": "undo_batch_id", "sonuc_zamani": "resolved_at",
    }),
    "hedefler.csv": (Goal, {
        "id": "pk", "ad": "name", "hedef_tutar": (_money, "target_minor", _SCALE), "para_birimi": _CURRENCY,
        "son_tarih": "target_date", "durum": (_state("etkin", "kapandi"), "closed_at"),
        "olusturma_zamani": "created_at", "kapanma_zamani": "closed_at",
    }),
    "hedef_baglari.csv": (GoalAccountLink, {
        "id": "pk", "hedef_id": "goal_id", "hedef_adi": "goal__name", "hesap_id": "account_id",
        "hesap_adi": "account__name", "durum": (_state("etkin", "kaldirildi"), "released_at"),
        "baglama_zamani": "created_at", "kaldirma_zamani": "released_at",
    }),
    "profil.csv": (FinancialProfile, {
        "id": "pk", "aylik_gelir": (_money, "income_minor", _SCALE), "aylik_gider": (_money, "expenses_minor", _SCALE),
        "para_birimi": _CURRENCY, "guncelleme_zamani": "updated_at", "gozden_gecirme_zamani": "reviewed_at",
    }),
    "gecmis_noktalari.csv": (WealthSnapshot, {
        "id": "pk", "tarih": "as_of_date", "ara_toplam": (_subtotal, "subtotal_minor", "minor_unit_scale", _HAS_VALUE),
        "para_birimi": "currency", "ondalik_basamak": "minor_unit_scale", "bilinmeyen_sayisi": "unknown_count",
        "eski_fiyat_sayisi": "stale_count", "hesaplama_surumu": "calculation_version",
        "durum": (_revision, "successor"), "onceki_kayit_id": "supersedes_id", "olusturma_zamani": "generated_at",
    }),
    "gecmis_satirlari.csv": (SnapshotLine, {
        "id": "pk", "nokta_id": "snapshot_id", "tarih": "snapshot__as_of_date", "hesap_id": "account_id",
        "hesap_adi": "account_name", "birim": "unit", "varlik_id": "asset_id", "miktar": "quantity",
        "birim_fiyat": "unit_price", "fiyat_tarihi": "price_date",
        "deger": (_money, "value_minor", "snapshot__minor_unit_scale"), "para_birimi": "snapshot__currency",
        "kayit_tarihi": "observation_date", "eski_fiyat": "stale", "sorun": "issue",
        "bakiye_id": "balance_observation_id", "miktar_id": "holding_observation_id", "fiyat_id": "price_observation_id",
    }),
    "aralik_onaylari.csv": (MovementConfirmation, {
        "id": "pk", "baslangic_nokta_id": "start_snapshot_id", "baslangic_tarihi": "start_snapshot__as_of_date",
        "bitis_nokta_id": "end_snapshot_id", "bitis_tarihi": "end_snapshot__as_of_date", "onay_zamani": "confirmed_at",
    }),
    "raporlar.csv": (MonthlyReport, {
        "id": "pk", "donem_baslangici": "period_start", "donem_sonu": "period_end", "para_birimi": "currency",
        "ondalik_basamak": "minor_unit_scale", "hesaplama_surumu": "calculation_version",
        "durum": (_revision, "successor"), "onceki_kayit_id": "supersedes_id", "nokta_id": "wealth_snapshot_id",
        "olusturma_zamani": "generated_at", "icerik": (_json, "payload"),
    }),
    "rapor_zamanlama.csv": (ReportSchedule, {
        "id": "pk", "etkin": "enabled", "ayin_gunu": "month_day", "saat": "at", "bu_zamandan_sonra": "active_from",
        "duraklatilma_zamani": "paused_at",
    }),
    "zamanlanmis_isler.csv": (JobOccurrence, {
        "id": "pk", "tur": "kind", "donem_baslangici": "period_start", "vade_zamani": "due_at", "durum": "status",
        "rapor_id": "report_id", "deneme_sayisi": "attempts", "son_deneme_zamani": "claimed_at", "sonuc_zamani": "resolved_at",
    }),
}

NOT_EXPORTED = {
    UpdateBatch: "Replay keys and fingerprints; its id joins the rows of one submission as islem_id.",
    Notification: "Only a read mark on a recurring result, which akis_sonuclari.csv holds.",
    User: "Sign-in identity: e-mail address and password hash.",
    Invitation: "Membership record with an e-mail address and a token hash.",
    AdminCredential: "Security key of the Admin, who has no financial records.",
    AdminEnrollmentCode: "Hash of a one-time enrollment code of the Admin.",
    AuthThrottle: "Hashed sign-in counters that belong to no User.",
}


def _csv_bytes(owner, model, columns):
    sources = [source if isinstance(source, tuple) else (_cell, source) for source in columns.values()]
    paths = list(dict.fromkeys(path for _, *names in sources for path in names))
    text = io.StringIO(newline="")
    writer = csv.writer(text)
    writer.writerow(columns)
    for values in model.objects.filter(owner=owner).order_by("pk").values_list(*paths):
        row = dict(zip(paths, values))
        writer.writerow([render(*(row[path] for path in names)) for render, *names in sources])
    return text.getvalue().encode("utf-8-sig")  # without the mark Excel misreads Turkish letters


def export_archive(owner, *, clock=utc_now):
    """The whole ZIP in memory, read from one committed state after due flows are posted; UpdateError "busy" otherwise.

    No price request and no history point: a download is not a page visit.
    """
    require_owner(owner)
    if not _resolve_for_read(owner, clock=clock):
        raise UpdateError(EXPORT_BUSY_MESSAGE, "busy")
    archive = io.BytesIO()
    try:
        with coherent_read(), zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
            for name, (model, columns) in EXPORTS.items():
                bundle.writestr(name, _csv_bytes(owner, model, columns))
    except OperationalError as error:
        if "locked" not in str(error).lower():
            raise
        raise UpdateError(EXPORT_BUSY_MESSAGE, "busy") from None
    return archive.getvalue()
