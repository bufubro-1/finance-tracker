"""Saved reports of the previous local calendar month: made on request, never changed afterwards (FR-043, BR-019)."""

from dataclasses import dataclass
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from django.db import IntegrityError, OperationalError
from django.db.models import Count, OuterRef, Subquery

from finance_tracker.finance_rules import PROFILE_REVIEW_DAYS, STALE_PRICE_DAYS, previous_month

from .account_rules import ACCOUNT_UNITS, format_minor, quantity_text
from .financial_profile import profile_summary
from .goals import NO_ACCOUNT_MESSAGE, goal_list
from .models import Account, MonthlyReport, UserSettings
from .services import (
    FLOW_MOVEMENT_LABELS, UpdateError, _account_overview, _aware_utc, _interval_movements, _load_history, _lost_race,
    _net_of, _new_snapshot, _owner_zone_name, _resolve_for_read, _signed_minor, _supported_currency, _value_date,
    capture_snapshots, coherent_read, owner_today, require_owner, utc_now,
)

INVALID_REPORT_MESSAGE = "Rapor bilgileri geçersiz."
REPORT_BUSY_MESSAGE = "Veritabanı meşgul olduğu için rapor oluşturulamadı. Biraz sonra yeniden deneyin."
STALE_REPORT_MESSAGE = "Dönem değişti veya sayfa eskidi. Aşağıdaki güncel dönemi kontrol edip yeniden deneyin."
UNSUPPORTED_CURRENCY_MESSAGE = "Mevcut para birimi ayarları desteklenmiyor. Rapor oluşturulmadı."


@dataclass(frozen=True)
class ReportResult:
    report: MonthlyReport
    created: bool


def _newest(owner, period_start):
    return MonthlyReport.objects.filter(owner=owner, period_start=period_start, successor__isnull=True).first()


def _iso(day):
    return None if day is None else day.isoformat()


def _exact(value):
    return None if value is None else quantity_text(value)


def _wealth(point, lines):
    return {
        # Without any known value the sum is unknown and not zero, as on the Geçmiş page.
        "subtotal_minor": point.subtotal_minor if any(line.value_minor is not None for line in lines) else None,
        "unknown_count": point.unknown_count, "stale_count": point.stale_count,
        "lines": [{
            "account_id": line.account_id, "account": line.account_name,
            "unit": line.asset.label if line.asset else ACCOUNT_UNITS[line.unit], "asset_id": line.asset_id,
            "quantity": _exact(line.quantity), "unit_price": _exact(line.unit_price), "price_date": _iso(line.price_date),
            "value_minor": line.value_minor, "observation_date": _iso(line.observation_date),
            "stale": line.stale, "issue": line.issue, "balance_observation_id": line.balance_observation_id,
            "holding_observation_id": line.holding_observation_id, "price_observation_id": line.price_observation_id,
        } for line in lines],
    }


def _movements(owner, start, end, rows):
    """Recorded movements of the month without undone ones; None is a total with a movement of unknown value."""
    names = {account.pk: account.name for account, *_ in rows.accounts}
    # The interval leaves its first day out, so it starts on the last day of the month before.
    pairs = sorted(
        ((movement, None if movement.account.unit == rows.currency else price)
         for movement, price in _interval_movements(owner, start - timedelta(days=1), end) if movement.withdrawn_at is None),
        key=lambda pair: (pair[0].effective_date, pair[0].pk),
    )
    inflow, outflow = (
        _net_of([pair for pair in pairs if pair[0].kind == kind], rows.currency) for kind in ("contribution", "withdrawal")
    )
    return {
        "in_minor": inflow, "out_minor": None if outflow is None else -outflow, "net_minor": _net_of(pairs, rows.currency),
        "lines": [{
            "movement_id": movement.pk, "date": movement.effective_date.isoformat(), "kind": movement.kind,
            "label": FLOW_MOVEMENT_LABELS[movement.kind], "account_id": movement.account_id,
            "account": names[movement.account_id], "counter_account_id": movement.counter_account_id,
            "counter_account": names.get(movement.counter_account_id), "amount": quantity_text(movement.amount),
            "unit": ACCOUNT_UNITS[movement.account.unit], "value_minor": _net_of([(movement, price)], rows.currency),
            "price_observation_id": price and price.pk, "unit_price": price and quantity_text(price.unit_price),
            "price_date": price and price.effective_date.isoformat(),
        } for movement, price in pairs],
    }


def _warnings(end, over_limit, wealth, movements, profile, *, differs):
    """Finished Turkish sentences, so that a saved report never changes its words."""
    def accounts(chosen):
        return ", ".join(dict.fromkeys(line["account"] for line in wealth["lines"] if chosen(line)))

    old = ", ".join(f"{line['account']} ({line['price_date']})" for line in wealth["lines"] if line["stale"])
    texts = [] if wealth["lines"] else [f"{end.isoformat()} tarihinde açık hesabınız yoktu; ay sonu değeri bilinmiyor."]
    for issue, text in (
        ("missing_balance", "Ay sonu bakiyesi bilinmeyen hesaplar"), ("missing_price", "Ay sonu fiyatı bilinmeyen hesaplar"),
        ("overflow", "Değeri desteklenen sınırı aşan hesaplar"),
    ):
        if names := accounts(lambda line: line["issue"] == issue):
            texts.append(f"{text}: {names}.")
    if old:
        texts.append(f"{STALE_PRICE_DAYS} günden eski fiyatla hesaplanan hesaplar: {old}.")
    if over_limit:
        texts.append("Ay sonu toplamı desteklenen sınırı aşıyor.")
    if movements["net_minor"] is None or movements["in_minor"] is None or movements["out_minor"] is None:
        texts.append("Bazı hareketlerin değeri bilinmiyor: o tarihte kullanılabilir fiyat yok veya tutar desteklenen sınırı aşıyor.")
    if differs:
        texts.append("Geçmiş'teki nokta farklı kayıtlarla kaydedilmişti.")
    if profile is None or (profile["income_minor"] is None and profile["expenses_minor"] is None):
        texts.append("Profil tahmini girilmemiş.")
    elif profile["review_due"]:
        texts.append(f"Profil tahminleri {PROFILE_REVIEW_DAYS} günden uzun süredir gözden geçirilmedi (son: {profile['reviewed_on']}).")
    return texts


def _build(owner, preferences, today, start, end, instant):
    """An unsaved report of the records as they are now; the caller holds the one transaction that reads them."""
    rows = _load_history(owner, preferences, today)
    point, lines = _new_snapshot(owner, rows, end, _value_date(rows, end), instant=instant)
    saved = rows.points.get(end)
    wealth, movements = _wealth(point, lines), _movements(owner, start, end, rows)
    goals = goal_list(owner, overview=_account_overview(owner, preferences, today))["active"]
    profile = profile_summary(owner, today=today)
    if profile is not None:
        profile["reviewed_on"] = profile["reviewed_on"].isoformat()
    return MonthlyReport(
        owner=owner, period_start=start, period_end=end, generated_at=instant, currency=point.currency,
        minor_unit_scale=point.minor_unit_scale, calculation_version=point.calculation_version, wealth_snapshot=saved,
        payload={
            # Local text, because a later change of the time zone must not change the page.
            "generated_local": instant.astimezone(ZoneInfo(_owner_zone_name(preferences))).strftime("%Y-%m-%d %H:%M"),
            "wealth": wealth, "movements": movements,
            "goals": [goal | {"target_date": goal["target_date"].isoformat()} for goal in goals],
            "profile": profile,
            "warnings": _warnings(end, point.subtotal_minor is None, wealth, movements, profile,
                                  differs=saved is not None and saved.source_digest != point.source_digest),
        },
    )


def generate_report(owner, *, period_start, expected_latest_id, clock=utc_now):
    """FR-043: save a new revision for the previous local month, also without any fresh data.

    expected_latest_id is the newest revision the caller saw, 0 for none. If there is a newer one by now, that one is
    returned and nothing is saved. Must run outside a transaction, see coherent_read. Makes no network request.
    """
    require_owner(owner)
    if type(period_start) is not date or type(expected_latest_id) is not int or expected_latest_id < 0:
        raise UpdateError(INVALID_REPORT_MESSAGE)
    instant = _aware_utc(clock)
    if not _resolve_for_read(owner, clock=lambda: instant):
        raise UpdateError(REPORT_BUSY_MESSAGE, "busy")
    capture_snapshots(owner, clock=lambda: instant)
    try:
        with coherent_read():
            if not Account.objects.filter(owner=owner).exists():
                raise UpdateError(NO_ACCOUNT_MESSAGE)
            preferences = UserSettings.objects.filter(owner=owner).first()
            if _supported_currency(preferences) is None:
                raise UpdateError(UNSUPPORTED_CURRENCY_MESSAGE)
            today = owner_today(preferences, instant)
            start, end = previous_month(today)
            latest = _newest(owner, start)
            if period_start != start or (latest is None and expected_latest_id):
                raise UpdateError(STALE_REPORT_MESSAGE, "stale")
            if latest is not None and latest.pk != expected_latest_id:
                return ReportResult(latest, False)
            report = _build(owner, preferences, today, start, end, instant)
            report.supersedes = latest
            report.save(force_insert=True)
            return ReportResult(report, True)
    except (IntegrityError, OperationalError) as error:
        if not _lost_race(error, MonthlyReport):
            raise
        # Another request may have saved its report. Query only after rollback.
        latest = _newest(owner, period_start)
        if latest is None or latest.pk == expected_latest_id:
            raise UpdateError(REPORT_BUSY_MESSAGE, "busy") from None
        return ReportResult(latest, False)


def has_report(owner, period_start):
    return MonthlyReport.objects.filter(owner=owner, period_start=period_start).exists()


def _text(minor):
    return None if minor is None else format_minor(minor)


def report_list(owner, *, clock=utc_now):
    """The newest revision of every month, newest month first, and what the form for the previous month needs."""
    require_owner(owner)
    preferences = UserSettings.objects.filter(owner=owner).first()
    start, _ = previous_month(owner_today(preferences, _aware_utc(clock)))
    # One statement for the rows and their counts: a report saved meanwhile is in both or in neither.
    chain = MonthlyReport.objects.filter(owner=OuterRef("owner"), period_start=OuterRef("period_start"))
    reports = MonthlyReport.objects.filter(owner=owner, successor__isnull=True).annotate(
        revisions=Subquery(chain.values("period_start").annotate(total=Count("pk")).values("total")),
    ).order_by("-period_start")
    rows = [{
        "id": report.pk, "period_start": report.period_start, "currency": report.currency,
        "subtotal": _text(report.payload["wealth"]["subtotal_minor"]), "warnings": len(report.payload["warnings"]),
        "unknown_count": report.payload["wealth"]["unknown_count"],
        "generated": report.payload["generated_local"], "revisions": report.revisions,
    } for report in reports]
    return {
        "period_start": start,
        "latest_id": next((row["id"] for row in rows if row["period_start"] == start), 0),
        "has_accounts": Account.objects.filter(owner=owner).exists(),
        "is_supported": _supported_currency(preferences) is not None,
        "reports": rows,
    }


def report_detail(owner, report_id):
    """One saved report ready to show, from its own row; only the list of revisions is read from the other rows."""
    require_owner(owner)
    report = MonthlyReport.objects.filter(owner=owner, pk=report_id).first()
    if report is None:
        raise UpdateError("Rapor bulunamadı.", "not_found")
    wealth, movements, profile = (report.payload[part] for part in ("wealth", "movements", "profile"))
    chain = MonthlyReport.objects.filter(owner=owner, period_start=report.period_start).order_by("pk")
    estimates = None
    if profile is not None and (profile["income_minor"], profile["expenses_minor"]) != (None, None):
        surplus = profile["surplus_minor"]
        estimates = {
            "income": _text(profile["income_minor"]), "expenses": _text(profile["expenses_minor"]),
            "surplus": None if surplus is None else _signed_minor(surplus), "is_deficit": surplus is not None and surplus < 0,
            "reviewed_on": profile["reviewed_on"],
        }
    net = movements["net_minor"]
    return {
        "report": report, "currency": report.currency, "generated": report.payload["generated_local"],
        "warnings": report.payload["warnings"], "goals": report.payload["goals"], "profile": estimates,
        "subtotal": _text(wealth["subtotal_minor"]),
        "is_complete": wealth["subtotal_minor"] is not None and not wealth["unknown_count"],
        "lines": [line | {"value": _text(line["value_minor"])} for line in wealth["lines"]],
        "inflow": _text(movements["in_minor"]), "outflow": _text(movements["out_minor"]),
        "net": None if net is None else _signed_minor(net),
        "movements": [
            line | {"value": None if line["value_minor"] is None else _signed_minor(line["value_minor"]),
                    "is_internal": line["counter_account_id"] is not None}
            for line in movements["lines"]
        ],
        "revisions": [
            {"id": pk, "number": number, "generated": generated, "is_shown": pk == report.pk}
            for number, (pk, generated) in enumerate(chain.values_list("pk", "payload__generated_local"), start=1)
        ][::-1],
    }
