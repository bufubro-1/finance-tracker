"""Owner-scoped synthetic openings, updates and reads; no integration or movement writes."""

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import hashlib
import json
import unicodedata
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Prefetch

from .account_rules import (
    account_name_key, clean_account_name, format_minor, parse_opening_balance,
    parse_quantity, quantity_text, validate_currency,
)
from finance_tracker.finance_rules import currency_scale, parse_money_minor

from .models import (
    ACCOUNT_KINDS, ASSET_CURRENCIES, COIN_KARATS, GOLD_UNITS,
    Account, Asset, BalanceObservation, HoldingObservation, UpdateBatch, UserSettings,
)


class CreationError(ValueError):
    def __init__(self, message, field=None):
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class CreationResult:
    account: Account
    created: bool


def require_owner(owner):
    """Prototype ordinary identities only; no application-admin bypass."""
    if (not owner.is_authenticated or not owner.pk or not owner.is_active
            or owner.is_staff or owner.is_superuser):
        raise PermissionDenied


def utc_now():
    return datetime.now(timezone.utc)


def _creation_replay(batch, fingerprint):
    if batch.fingerprint != fingerprint:
        raise CreationError("Bu gönderim daha önce farklı bilgilerle kullanıldı. Yeni bir hesap oluşturma formu açın.")
    return CreationResult(batch.observations.select_related("account").get().account, False)


def _aware_utc(clock):
    instant = clock()
    if not isinstance(instant, datetime) or instant.utcoffset() is None:
        raise ValueError("Opening clock must supply an aware datetime.")
    return instant.astimezone(timezone.utc)


def _fingerprint(canonical):
    return hashlib.sha256(json.dumps(canonical, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()


def create_savings_account(owner, *, name, currency, opening_balance, submission_key, kind="savings", clock=utc_now):
    require_owner(owner)
    if kind not in ACCOUNT_KINDS:
        raise CreationError("Geçerli bir hesap türü seçin.", "kind")
    name = clean_account_name(name)
    normalized_name = account_name_key(name)
    currency = validate_currency(currency)
    minor = parse_opening_balance(opening_balance)
    key = UUID(str(submission_key))
    # "savings" keeps the pre-kind shape so stored fingerprints still replay.
    fingerprint = _fingerprint([name, currency, 2, minor] + ([] if kind == "savings" else [kind]))
    try:
        with transaction.atomic():
            existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
            if existing:
                return _creation_replay(existing, fingerprint)
            instant = _aware_utc(clock)
            UserSettings.objects.get_or_create(
                owner=owner, defaults={"reporting_currency": currency, "minor_unit_scale": 2},
            )
            # Row lock: a concurrent currency change waits for this account to commit.
            preferences = UserSettings.objects.select_for_update().get(owner=owner)
            if (preferences.reporting_currency, preferences.minor_unit_scale) != (currency, 2):
                raise CreationError("Mevcut para birimi ayarları desteklenmiyor. Hesap kaydedilmedi.", "currency")
            batch = UpdateBatch.objects.create(
                owner=owner, submission_key=key, fingerprint=fingerprint, recorded_at=instant,
            )
            account = Account.objects.create(
                owner=owner, name=name, normalized_name=normalized_name, kind=kind, created_at=instant,
            )
            BalanceObservation.objects.create(
                owner=owner, account=account, batch=batch, cash_minor=minor,
                effective_date=instant.date(), recorded_at=instant,
            )
            return CreationResult(account, True)
    except IntegrityError:
        # Another request may have committed the same intent. Query only after rollback.
        existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
        if existing:
            return _creation_replay(existing, fingerprint)
        if Account.objects.filter(owner=owner, normalized_name=normalized_name).exists():
            raise CreationError("Bu adla bir hesabınız zaten var. Farklı bir ad seçin.", "name") from None
        raise
    except OperationalError as error:
        if "locked" not in str(error).lower():
            raise
        raise CreationError("Yerel veritabanı meşgul. Formu tekrar gönderin; açılış bakiyesi yalnızca bir kez kaydedilir.") from None


class UpdateError(ValueError):
    """code: invalid | not_found | stale | key_conflict | reason_required | busy."""
    def __init__(self, message, code="invalid"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class HoldingChange:
    asset_id: int
    quantity: object  # str, Decimal or int; parsed exactly, never float. 0 closes the position


@dataclass(frozen=True)
class BalanceChange:
    account_id: int
    expected_version: int
    amount: object  # str, Decimal or int major units; parsed exactly, never float. None: cash unchanged
    effective_date: date
    reason: str = ""
    holdings: tuple = ()


@dataclass(frozen=True)
class UpdateResult:
    batch: UpdateBatch
    observations: list
    created: bool
    holdings: list = field(default_factory=list)


def _clean_change(change, currency):
    if (not isinstance(change, BalanceChange) or type(change.account_id) is not int
            or type(change.expected_version) is not int or change.expected_version < 1
            or type(change.effective_date) is not date or not isinstance(change.reason, str)
            or type(change.holdings) is not tuple
            or any(not isinstance(h, HoldingChange) or type(h.asset_id) is not int for h in change.holdings)):
        raise UpdateError("Güncelleme bilgileri geçersiz.")
    reason = change.reason.strip()
    if len(reason) > 200 or any(unicodedata.category(c).startswith("C") for c in reason):
        raise UpdateError("Neden en fazla 200 karakter olabilir ve kontrol karakteri içeremez.")
    try:
        minor = None if change.amount is None else parse_money_minor(change.amount, currency)
    except ValueError:
        raise UpdateError("Geçerli, sıfır veya pozitif bir tutar girin.") from None
    try:
        holdings = sorted((h.asset_id, parse_quantity(h.quantity)) for h in change.holdings)
    except ValueError:
        raise UpdateError("Geçerli, sıfır veya pozitif bir miktar girin (en fazla 8 ondalık basamak).") from None
    if len({asset_id for asset_id, _ in holdings}) != len(holdings):
        raise UpdateError("Her varlığı bir güncellemede yalnızca bir kez girin.")
    if minor is None and not holdings:
        raise UpdateError("Nakit bakiyesi veya en az bir varlık miktarı girin.")
    return change, minor, reason, holdings


def _update_replay(batch, fingerprint):
    if batch.fingerprint != fingerprint:
        raise UpdateError("Bu gönderim daha önce farklı bilgilerle kullanıldı. Formu yeniden açın.", "key_conflict")
    return UpdateResult(
        batch, list(batch.observations.order_by("account_id")), False,
        list(batch.holdings.order_by("account_id", "asset_id")),
    )


def _busy_or_raise(error):
    if "locked" not in str(error).lower():
        raise error
    raise UpdateError("Yerel veritabanı meşgul. Tekrar gönderin; güncelleme yalnızca bir kez kaydedilir.", "busy") from None


def _supersede(model, reason, **chain):
    """Current tip of one account/date (and asset) chain; replacing it needs a reason."""
    tip = model.objects.filter(successor__isnull=True, **chain).first()
    if tip and not reason:
        raise UpdateError("Bu tarih için kayıt var; düzeltme nedeni girin.", "reason_required")
    return tip


def record_balance_update(owner, *, changes, submission_key, clock=utc_now):
    """One atomic submission for one or more owned accounts; see DATA_MODEL concurrency rules."""
    require_owner(owner)
    key = UUID(str(submission_key))
    if not changes or len({c.account_id for c in changes if isinstance(c, BalanceChange)}) != len(changes):
        raise UpdateError("En az bir ve her hesap için yalnızca bir güncelleme girin.")
    fingerprint = None
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            today = instant.date()
            preferences = UserSettings.objects.filter(owner=owner).first()
            if preferences is None:
                raise UpdateError("Güncellenecek hesap bulunamadı.", "not_found")
            cleaned = sorted((_clean_change(c, preferences.reporting_currency) for c in changes),
                             key=lambda item: item[0].account_id)
            # Cash-only items keep the TASK-003 shape so stored fingerprints still replay.
            fingerprint = _fingerprint({"kind": "balance_update", "items": [
                [c.account_id, c.expected_version, minor, c.effective_date.isoformat(), reason]
                + ([[[asset_id, quantity_text(q)] for asset_id, q in holdings]] if holdings else [])
                for c, minor, reason, holdings in cleaned]})
            # Deterministic pk order avoids deadlocks; foreign ids simply do not match.
            accounts = {a.pk: a for a in Account.objects.select_for_update().filter(
                owner=owner, pk__in=[c.account_id for c, *_ in cleaned]).order_by("pk")}
            # Replay is decided after the locks, before versions: a race loser sees the winner's batch.
            existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
            if existing:
                return _update_replay(existing, fingerprint)
            asset_ids = {asset_id for *_, holdings in cleaned for asset_id, _ in holdings}
            assets = list(Asset.objects.filter(owner=owner, pk__in=asset_ids))
            if len(accounts) != len(cleaned) or len(assets) != len(asset_ids):
                raise UpdateError("Güncellenecek hesap bulunamadı.", "not_found")
            if any(a.currency == preferences.reporting_currency for a in assets):
                raise UpdateError("Raporlama para birimindeki tutarı nakit bakiyesi olarak girin.")
            for c, *_ in cleaned:
                if c.effective_date > today:
                    raise UpdateError("Geçerlilik tarihi gelecekte olamaz.")
                if accounts[c.account_id].version != c.expected_version:
                    raise UpdateError("Hesap başka bir güncellemeyle değişti. Formu aşağıdaki bağlantıyla yeniden açıp tekrar deneyin.", "stale")
            batch = UpdateBatch.objects.create(
                owner=owner, submission_key=key, fingerprint=fingerprint, recorded_at=instant,
            )
            written, held = [], []
            for c, minor, reason, holdings in cleaned:
                account = accounts[c.account_id]
                row = {"owner": owner, "account": account, "batch": batch, "effective_date": c.effective_date,
                       "recorded_at": instant, "reason": reason}
                if minor is not None:
                    tip = _supersede(BalanceObservation, reason, account=account, effective_date=c.effective_date)
                    written.append(BalanceObservation.objects.create(cash_minor=minor, supersedes=tip, **row))
                for asset_id, quantity in holdings:
                    tip = _supersede(HoldingObservation, reason, account=account, asset_id=asset_id,
                                     effective_date=c.effective_date)
                    held.append(HoldingObservation.objects.create(
                        asset_id=asset_id, quantity=quantity, supersedes=tip, **row))
                account.version += 1
                account.save(update_fields=["version"])
            return UpdateResult(batch, written, True, held)
    except IntegrityError:
        existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
        if existing and fingerprint:
            return _update_replay(existing, fingerprint)
        raise
    except OperationalError as error:
        _busy_or_raise(error)


def _asset_identity(kind, currency="", unit="", karat=0):
    valid = type(karat) is int and (
        (kind == "currency" and currency in ASSET_CURRENCIES and unit == "" and karat == 0)
        or (kind == "gold" and currency == "" and unit in GOLD_UNITS
            and (karat == 0 if unit == "gram" else karat in COIN_KARATS))
    )
    if not valid:
        raise UpdateError("Geçerli bir varlık ve ayar seçin.")
    return kind, currency, unit, karat


def get_or_create_asset(owner, *, kind, currency="", unit="", karat=0):
    """Owner-scoped and idempotent; the unique key absorbs a concurrent create."""
    require_owner(owner)
    _asset_identity(kind, currency, unit, karat)
    preferences = UserSettings.objects.filter(owner=owner).first()
    if preferences is None:
        raise UpdateError("Güncellenecek hesap bulunamadı.", "not_found")
    if currency == preferences.reporting_currency:
        raise UpdateError("Raporlama para birimindeki tutarı nakit bakiyesi olarak girin.")
    return Asset.objects.get_or_create(owner=owner, kind=kind, currency=currency, unit=unit, karat=karat)[0]


def record_account_update(owner, *, account_id, expected_version, effective_date, submission_key,
                          amount=None, reason="", holdings=(), clock=utc_now):
    """One account, with holdings given as (asset fields, quantity); new assets roll back with a failure."""
    require_owner(owner)
    try:
        with transaction.atomic():
            # One creation order for every submission, so two of them cannot deadlock on the unique key.
            ordered = sorted(holdings, key=lambda item: _asset_identity(**item[0]))
            resolved = tuple(HoldingChange(get_or_create_asset(owner, **asset).pk, quantity)
                             for asset, quantity in ordered)
            return record_balance_update(owner, changes=[BalanceChange(
                account_id, expected_version, amount, effective_date, reason, resolved,
            )], submission_key=submission_key, clock=clock)
    except OperationalError as error:
        _busy_or_raise(error)


class CurrencyLockedError(ValueError):
    pass


def set_reporting_currency(owner, currency):
    """FR-002: allowed only before the owner has an account (PostgreSQL trigger enforces it too)."""
    require_owner(owner)
    scale = currency_scale(currency)
    locked = CurrencyLockedError("Hesap oluşturulduktan sonra para birimi değiştirilemez.")
    with transaction.atomic():
        # A missing row must not be re-created with another currency once accounts exist.
        if not UserSettings.objects.filter(owner=owner).exists() and Account.objects.filter(owner=owner).exists():
            raise locked
        # get_or_create absorbs concurrent first use (and an uncommitted first-account settings row).
        UserSettings.objects.get_or_create(owner=owner, defaults={"reporting_currency": currency, "minor_unit_scale": scale})
        preferences = UserSettings.objects.select_for_update().get(owner=owner)
        if (preferences.reporting_currency, preferences.minor_unit_scale) == (currency, scale):
            return preferences
        if Account.objects.filter(owner=owner).exists():  # re-checked on the locked row
            raise locked
        preferences.reporting_currency, preferences.minor_unit_scale = currency, scale
        preferences.save()
        return preferences


def recorded_accounts(owner, *, clock=utc_now):
    """One owner-scoped query set supplies both cards and the exact subtotal."""
    require_owner(owner)
    with transaction.atomic():
        preferences = UserSettings.objects.filter(owner=owner).first()
        # Latest eligible active revision: effective <= today (UTC date; no user timezone yet), then recorded order.
        today = _aware_utc(clock).date()
        eligible = {"effective_date__lte": today, "successor__isnull": True}
        newest_first = ("-effective_date", "-recorded_at", "-pk")
        accounts = list(Account.objects.filter(owner=owner).prefetch_related(
            Prefetch("observations", to_attr="opening_records",
                     queryset=BalanceObservation.objects.filter(**eligible).order_by(*newest_first)),
            Prefetch("holdings", to_attr="holding_records",
                     queryset=HoldingObservation.objects.filter(**eligible).select_related("asset").order_by(*newest_first)),
        ))
    currency_ok = preferences is not None and (
        preferences.reporting_currency, preferences.minor_unit_scale
    ) == ("USD", 2)
    total = 0
    unknown = 0
    cards = []
    slices = []
    for account in accounts:
        known = currency_ok and bool(account.opening_records)
        observation = account.opening_records[0] if known else None
        latest = {}
        for row in account.holding_records:
            latest.setdefault(row.asset_id, row)
        # BR-002: an open position has no price yet, so the account's value is unknown, never zero.
        held = sorted((row for row in latest.values() if row.quantity != 0),
                      key=lambda r: (r.asset.kind, r.asset.currency, r.asset.unit, r.asset.karat))
        if known:
            total += observation.cash_minor
        unknown += bool(held) or not known
        card = {
            "id": account.pk, "name": account.name,
            "currency": "USD" if currency_ok else "Desteklenmeyen para birimi",
            "balance": format_minor(observation.cash_minor) if known else None,
            "minor": observation.cash_minor if known else None,
            "effective_date": observation.effective_date if known else None,
            "swatch": None,
            "kind_label": ACCOUNT_KINDS[account.kind],
            "updated": account.version > 1,
            "holdings": [f"{quantity_text(row.quantity)} {row.asset.label}" for row in held],
        }
        if known:
            # Swatches cycle through six chart colours; the table and tooltip tell accounts apart.
            card["swatch"] = len(slices) % 6 + 1
            slices.append({"name": account.name, "minor": card["minor"], "text": f"USD {card['balance']}"})
        cards.append(card)
    # Display strings come from the server; the browser only uses the integers for arc size (BR-011).
    summary = "; ".join(f"{item['name']} {item['text']}" for item in slices) or "Bilinen bakiye yok"
    if unknown:
        summary += f"; {unknown} hesap için değer bilinmiyor (dış kesikli yay, pay değil)"
    return {
        "accounts": cards, "account_count": len(cards), "total_balance": format_minor(total),
        "total_complete": not unknown, "currency": "USD" if currency_ok else None,
        "chart": {"slices": slices, "unknown": unknown}, "chart_summary": f"Hesaba göre dağılım: {summary}",
    }
