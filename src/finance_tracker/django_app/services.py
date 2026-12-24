"""Owner-scoped synthetic openings, updates, movement annotations, onboarding and reads; no external integration writes."""

from calendar import monthrange
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
import hashlib
import json
import unicodedata
from uuid import UUID, uuid4, uuid5
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import Count, Exists, F, Max, OuterRef, Prefetch, Q, Window
from django.db.models.functions import Coalesce, RowNumber

from . import price_provider
from .account_rules import (
    ACCOUNT_UNITS, DEFAULT_REPORTING_CURRENCY, DEFAULT_TIMEZONE, MAX_MINOR, MAX_QUANTITY,
    PROTOTYPE_SCALE, SUPPORTED_CURRENCIES, WEEKDAY_LABELS, account_name_key, clean_account_name,
    clean_flow_name, format_minor, parse_opening_balance, parse_quantity, quantity_text,
    validate_currency, validate_unit,
)
from finance_tracker.finance_rules import (
    STALE_PRICE_DAYS, Attribution, AttributionStatus, attribute_change, currency_scale, distribution_shares,
    holding_value_minor, is_price_stale, local_date,
    net_external_contributions, parse_decimal, parse_money_minor, recurring_due_dates,
    total_wealth,
)

from .models import (
    ACCOUNT_KINDS, ASSET_CURRENCIES, GOLD_UNITS,
    INTERNAL_MOVEMENT_KINDS, MOVEMENT_KINDS, MOVEMENT_RULE_KINDS, PRICE_SOURCES,
    Account, Asset, BalanceObservation, HoldingObservation, MovementConfirmation,
    Notification, PriceObservation, RecurringFlow, RecurringOccurrence, SavingsMovement, SnapshotLine,
    UpdateBatch, UserSettings, WealthSnapshot,
)


class CreationError(ValueError):
    def __init__(self, message, field=None):
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class CreationResult:
    account: Account
    created: bool


DUPLICATE_ACCOUNT_NAME = "Bu adla bir hesabınız zaten var. Farklı bir ad seçin."
STALE_ACCOUNT_MESSAGE = "Hesap başka bir güncellemeyle değişti. Formu aşağıdaki bağlantıyla yeniden açıp tekrar deneyin."
ONBOARDING_ACCOUNTS = (
    ("TRY", "TL hesabı"),
    ("USD", "Dolar hesabı"),
    ("EUR", "Euro hesabı"),
    ("gold", "Altın hesabı"),
)


def require_owner(owner):
    """Prototype ordinary identities only; no application-admin bypass."""
    if (not owner.is_authenticated or not owner.pk or not owner.is_active
            or owner.is_staff or owner.is_superuser):
        raise PermissionDenied


def utc_now():
    return datetime.now(timezone.utc)


def _owner_zone_name(preferences):
    return preferences.timezone if preferences and preferences.timezone else DEFAULT_TIMEZONE


def owner_today(preferences, instant):
    """Owner's local calendar date; a missing settings row uses the default zone (DEC-047)."""
    return local_date(instant, _owner_zone_name(preferences))


def account_asset_spec(unit):
    if unit == "gold":
        return {"kind": "gold", "currency": "", "unit": "gram", "karat": 0}
    if unit in ASSET_CURRENCIES:
        return {"kind": "currency", "currency": unit, "unit": "", "karat": 0}
    raise UpdateError("Geçerli bir birim seçin.")


def _asset_matches_unit(asset, unit):
    if unit == "gold":
        return (asset.kind, asset.currency, asset.unit, asset.karat) == ("gold", "", "gram", 0)
    if unit in ASSET_CURRENCIES:
        return (asset.kind, asset.currency, asset.unit, asset.karat) == ("currency", unit, "", 0)
    return False


def _creation_replay(batch, fingerprint):
    if batch.fingerprint != fingerprint:
        raise CreationError("Bu gönderim daha önce farklı bilgilerle kullanıldı. Yeni bir hesap oluşturma formu açın.")
    obs = batch.observations.select_related("account").first() or batch.holdings.select_related("account").first()
    return CreationResult(obs.account, False)


def _aware_utc(clock):
    instant = clock()
    if not isinstance(instant, datetime) or instant.utcoffset() is None:
        raise ValueError("Opening clock must supply an aware datetime.")
    return instant.astimezone(timezone.utc)


def _fingerprint(canonical):
    return hashlib.sha256(json.dumps(canonical, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()


def create_savings_account(owner, *, name, unit, opening_balance, submission_key, kind="savings", clock=utc_now):
    require_owner(owner)
    if kind not in ACCOUNT_KINDS:
        raise CreationError("Geçerli bir hesap türü seçin.", "kind")
    try:
        name = clean_account_name(name)
    except ValueError as error:
        raise CreationError(str(error), "name") from None
    normalized_name = account_name_key(name)
    try:
        unit = validate_unit(unit)
    except ValueError as error:
        raise CreationError(str(error), "unit") from None
    if unit in SUPPORTED_CURRENCIES:
        try:
            minor = parse_opening_balance(opening_balance)
        except ValueError as error:
            raise CreationError(str(error), "opening_balance") from None
        with localcontext() as context:
            context.prec = 80
            quantity = Decimal(minor).scaleb(-PROTOTYPE_SCALE)
    else:
        minor = None
        try:
            quantity = parse_quantity(opening_balance)
        except ValueError:
            raise CreationError(
                "Sıfır veya pozitif bir gram miktarı girin (en fazla 8 ondalık basamak, nokta kullanın).",
                "opening_balance",
            ) from None
    key = UUID(str(submission_key))
    fingerprint = None
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            UserSettings.objects.get_or_create(
                owner=owner,
                defaults={"reporting_currency": DEFAULT_REPORTING_CURRENCY, "minor_unit_scale": PROTOTYPE_SCALE},
            )
            # Row lock: a concurrent currency change waits for this account to commit.
            preferences = UserSettings.objects.select_for_update().get(owner=owner)
            if (preferences.reporting_currency not in SUPPORTED_CURRENCIES
                    or preferences.minor_unit_scale != PROTOTYPE_SCALE):
                raise CreationError("Mevcut para birimi ayarları desteklenmiyor. Hesap kaydedilmedi.", "unit")
            is_reporting = unit == preferences.reporting_currency
            # "savings" reporting-currency keeps the pre-kind shape so stored fingerprints still replay.
            if is_reporting:
                fingerprint = _fingerprint([name, unit, 2, minor] + ([] if kind == "savings" else [kind]))
            else:
                fingerprint = _fingerprint(
                    [name, unit, "q", quantity_text(quantity)] + ([] if kind == "savings" else [kind])
                )
            existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
            if existing:
                return _creation_replay(existing, fingerprint)
            batch = UpdateBatch.objects.create(
                owner=owner, submission_key=key, fingerprint=fingerprint, recorded_at=instant,
            )
            account = Account.objects.create(
                owner=owner, name=name, normalized_name=normalized_name, kind=kind, unit=unit, created_at=instant,
            )
            if is_reporting:
                BalanceObservation.objects.create(
                    owner=owner, account=account, batch=batch, cash_minor=minor,
                    effective_date=owner_today(preferences, instant), recorded_at=instant, origin="owner",
                )
            else:
                asset = Asset.objects.get_or_create(owner=owner, **account_asset_spec(unit))[0]
                HoldingObservation.objects.create(
                    owner=owner, account=account, asset=asset, batch=batch, quantity=quantity,
                    effective_date=owner_today(preferences, instant), recorded_at=instant, origin="owner",
                )
            return CreationResult(account, True)
    except IntegrityError:
        # Another request may have committed the same intent. Query only after rollback.
        existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
        if existing and fingerprint:
            return _creation_replay(existing, fingerprint)
        if Account.objects.filter(owner=owner, normalized_name=normalized_name).exists():
            raise CreationError(DUPLICATE_ACCOUNT_NAME, "name") from None
        raise
    except OperationalError as error:
        if "locked" not in str(error).lower():
            raise
        raise CreationError("Yerel veritabanı meşgul. Formu tekrar gönderin; açılış bakiyesi yalnızca bir kez kaydedilir.") from None


def complete_onboarding(owner, *, reporting_currency, amounts, submission_key, clock=utc_now):
    """Set reporting currency and open all supplied starting accounts in one atomic transaction."""
    require_owner(owner)
    key = UUID(str(submission_key))
    try:
        reporting_currency = validate_currency(reporting_currency)
    except ValueError as error:
        raise CreationError(str(error), "reporting_currency") from None
    if not isinstance(amounts, dict) or any(unit not in ACCOUNT_UNITS for unit in amounts):
        raise CreationError("Geçersiz başlangıç tutarı bilgisi.")
    entries = []
    for unit, account_name in ONBOARDING_ACCOUNTS:
        raw = amounts.get(unit, "")
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue
        if unit == "gold":
            try:
                parse_quantity(raw)
            except ValueError:
                raise CreationError(
                    "Sıfır veya pozitif bir gram miktarı girin (en fazla 8 ondalık basamak, nokta kullanın).",
                    f"amount_{unit}",
                ) from None
        else:
            try:
                parse_opening_balance(raw)
            except ValueError as error:
                raise CreationError(str(error), f"amount_{unit}") from None
        entries.append((unit, account_name, raw))
    with transaction.atomic():
        try:
            preferences = set_reporting_currency(owner, reporting_currency)
        except CurrencyLockedError as error:
            raise CreationError(str(error), "reporting_currency") from None
        results = []
        for unit, account_name, raw in entries:
            try:
                results.append(create_savings_account(
                    owner,
                    name=account_name,
                    unit=unit,
                    opening_balance=raw,
                    submission_key=uuid5(key, unit),
                    clock=clock,
                ))
            except CreationError as error:
                field = f"amount_{unit}" if error.field in ("name", "unit", "opening_balance") else None
                raise CreationError(str(error), field) from None
        return preferences, results


class UpdateError(ValueError):
    """code: invalid | not_found | stale | archived | duplicate | key_conflict | reason_required | busy | api_price."""
    def __init__(self, message, code="invalid"):
        super().__init__(message)
        self.code = code


HOLDING_MODES = ("set", "add")


@dataclass(frozen=True)
class HoldingChange:
    asset_id: int
    quantity: object  # str, Decimal or int; parsed exactly, never float. 0 closes the position
    mode: str = "set"  # "set" (new total) | "add" (delta added to latest <= effective_date)


@dataclass(frozen=True)
class MovementChange:
    kind: str
    amount: object  # str, Decimal or int in the account's unit; parsed exactly, never float; must be > 0
    counter_account_id: int | None = None


@dataclass(frozen=True)
class BalanceChange:
    account_id: int
    expected_version: int
    amount: object  # str, Decimal or int major units; parsed exactly, never float. None: cash unchanged
    effective_date: date
    reason: str = ""
    holdings: tuple = ()
    movement: MovementChange | None = None


@dataclass(frozen=True)
class UpdateResult:
    batch: UpdateBatch
    observations: list
    created: bool
    holdings: list = field(default_factory=list)
    movements: list = field(default_factory=list)


def _clean_change(change, currency):
    if (not isinstance(change, BalanceChange) or type(change.account_id) is not int
            or type(change.expected_version) is not int or change.expected_version < 1
            or type(change.effective_date) is not date or not isinstance(change.reason, str)
            or type(change.holdings) is not tuple
            or (change.movement is not None and not isinstance(change.movement, MovementChange))
            or any(not isinstance(h, HoldingChange) or type(h.asset_id) is not int or h.mode not in HOLDING_MODES
                   for h in change.holdings)):
        raise UpdateError("Güncelleme bilgileri geçersiz.")
    reason = change.reason.strip()
    if len(reason) > 200 or any(unicodedata.category(c).startswith("C") for c in reason):
        raise UpdateError("Neden en fazla 200 karakter olabilir ve kontrol karakteri içeremez.")
    try:
        minor = None if change.amount is None else parse_money_minor(change.amount, currency)
    except ValueError:
        raise UpdateError("Geçerli, sıfır veya pozitif bir tutar girin.") from None
    try:
        holdings = sorted((h.asset_id, parse_quantity(h.quantity), h.mode) for h in change.holdings)
    except ValueError:
        raise UpdateError("Geçerli, sıfır veya pozitif bir miktar girin (en fazla 8 ondalık basamak).") from None
    if len({asset_id for asset_id, *_ in holdings}) != len(holdings):
        raise UpdateError("Her varlığı bir güncellemede yalnızca bir kez girin.")
    movement = None
    if change.movement is not None:
        m = change.movement
        if type(m.kind) is not str or m.kind not in MOVEMENT_KINDS:
            raise UpdateError("Geçerli bir değişiklik türü seçin.")
        try:
            movement_amount = parse_quantity(m.amount)
        except ValueError:
            raise UpdateError("Geçerli, pozitif bir değişiklik tutarı girin.") from None
        if movement_amount <= 0:
            raise UpdateError("Değişiklik tutarı sıfırdan büyük olmalıdır.")
        if m.kind in INTERNAL_MOVEMENT_KINDS:
            if type(m.counter_account_id) is not int:
                raise UpdateError("Transfer için karşı hesap seçin.")
            if m.counter_account_id == change.account_id:
                raise UpdateError("Karşı hesap güncellenen hesaptan farklı olmalıdır.")
        elif m.counter_account_id is not None:
            raise UpdateError("Karşı hesap yalnızca transfer için seçilebilir.")
        movement = (m.kind, movement_amount, m.counter_account_id)
    if minor is None and not holdings:
        raise UpdateError("Nakit bakiyesi veya en az bir varlık miktarı girin.")
    return change, minor, reason, holdings, movement


def _update_replay(batch, fingerprint):
    if batch.fingerprint != fingerprint:
        raise UpdateError("Bu gönderim daha önce farklı bilgilerle kullanıldı. Formu yeniden açın.", "key_conflict")
    return UpdateResult(
        batch, list(batch.observations.order_by("account_id")), False,
        list(batch.holdings.order_by("account_id", "asset_id")),
        list(batch.movements.order_by("account_id", "pk")),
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
    resolve_due_occurrences(owner, clock=clock)
    fingerprint = None
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            preferences = UserSettings.objects.filter(owner=owner).first()
            if preferences is None:
                raise UpdateError("Güncellenecek hesap bulunamadı.", "not_found")
            today = owner_today(preferences, instant)
            cleaned = sorted((_clean_change(c, preferences.reporting_currency) for c in changes),
                             key=lambda item: item[0].account_id)
            # Cash-only, set-mode and add-mode items without a movement keep the existing fingerprint shape.
            fingerprint = _fingerprint({"kind": "balance_update", "items": [
                [c.account_id, c.expected_version, minor, c.effective_date.isoformat(), reason]
                + ([[[asset_id, ("+" if mode == "add" else "") + quantity_text(q)]
                     for asset_id, q, mode in holdings]] if holdings else [])
                + ([["m", movement[0], quantity_text(movement[1]), movement[2]]] if movement else [])
                for c, minor, reason, holdings, movement in cleaned]})
            # Deterministic pk order avoids deadlocks; foreign ids simply do not match.
            accounts = {a.pk: a for a in Account.objects.select_for_update().filter(
                owner=owner, pk__in=[c.account_id for c, *_ in cleaned]).order_by("pk")}
            # Replay is decided after the locks, before versions: a race loser sees the winner's batch.
            existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
            if existing:
                return _update_replay(existing, fingerprint)
            asset_ids = {asset_id for *_, holdings, _ in cleaned for asset_id, *_ in holdings}
            assets = {a.pk: a for a in Asset.objects.filter(owner=owner, pk__in=asset_ids)}
            counter_ids = {movement[2] for *_, movement in cleaned if movement and movement[2] is not None}
            counter_accounts = {a.pk: a for a in Account.objects.filter(owner=owner, pk__in=counter_ids)}
            if (len(accounts) != len(cleaned) or len(assets) != len(asset_ids)
                    or len(counter_accounts) != len(counter_ids)):
                raise UpdateError("Güncellenecek hesap bulunamadı.", "not_found")
            for c, minor, reason, holdings, movement in cleaned:
                account = accounts[c.account_id]
                is_reporting = account.unit == preferences.reporting_currency
                if minor is not None and not is_reporting:
                    raise UpdateError("Raporlama para birimi dışındaki hesaplarda nakit bakiyesi kaydedilemez.")
                if holdings and is_reporting:
                    raise UpdateError("Raporlama para birimindeki hesapta yalnızca nakit bakiyesi kaydedilebilir.")
                for asset_id, quantity, _ in holdings:
                    if not _asset_matches_unit(assets[asset_id], account.unit):
                        raise UpdateError("Bu hesaba yalnızca kendi birimine ait varlık kaydedilebilir.")
                    if account.unit != "gold":
                        try:
                            parse_money_minor(quantity, account.unit)
                        except ValueError:
                            raise UpdateError(
                                "Geçerli, sıfır veya pozitif bir tutar girin (en fazla 2 ondalık basamak)."
                            ) from None
                if movement is not None:
                    _, m_amount, counter_id = movement
                    if is_reporting and minor is None:
                        raise UpdateError("Değişikliğin kaynağı yalnızca nakit bakiyesi girildiğinde kaydedilebilir.")
                    if not is_reporting and not holdings:
                        raise UpdateError("Değişikliğin kaynağı yalnızca hesabın kendi bakiye güncellemesiyle kaydedilebilir.")
                    if account.unit != "gold":
                        try:
                            parse_money_minor(m_amount, account.unit)
                        except ValueError:
                            raise UpdateError(
                                "Geçerli, pozitif bir değişiklik tutarı girin (en fazla 2 ondalık basamak)."
                            ) from None
                    if counter_id is not None and counter_accounts[counter_id].unit != account.unit:
                        raise UpdateError("Transfer yalnızca aynı birimdeki hesaplar arasında yapılabilir.")
                if account.archived_at is not None:
                    raise UpdateError("Arşivlenmiş hesap güncellenemez.", "archived")
                if movement and movement[2] is not None and counter_accounts[movement[2]].archived_at is not None:
                    raise UpdateError("Arşivlenmiş hesap karşı hesap olarak seçilemez.", "archived")
                if c.effective_date > today:
                    raise UpdateError("Geçerlilik tarihi gelecekte olamaz.")
                if account.version != c.expected_version:
                    raise UpdateError(STALE_ACCOUNT_MESSAGE, "stale")
            batch = UpdateBatch.objects.create(
                owner=owner, submission_key=key, fingerprint=fingerprint, recorded_at=instant,
            )
            written, held, movements = [], [], []
            for c, minor, reason, holdings, movement in cleaned:
                account = accounts[c.account_id]
                row = {"owner": owner, "account": account, "batch": batch, "effective_date": c.effective_date,
                       "recorded_at": instant, "reason": reason, "origin": "owner"}
                if minor is not None:
                    tip = _supersede(BalanceObservation, reason, account=account, effective_date=c.effective_date)
                    written.append(BalanceObservation.objects.create(cash_minor=minor, supersedes=tip, **row))
                    if tip is not None:
                        superseded_batches = BalanceObservation.objects.filter(
                            owner=owner, account=account, effective_date=c.effective_date, successor__isnull=False,
                        ).values("batch_id")
                        SavingsMovement.objects.filter(
                            owner=owner, account=account, effective_date=c.effective_date,
                            withdrawn_at__isnull=True, batch_id__in=superseded_batches,
                        ).update(withdrawn_at=instant)
                for asset_id, quantity, mode in holdings:
                    if mode == "add":
                        if HoldingObservation.objects.filter(
                            account=account, asset_id=asset_id, successor__isnull=True,
                            effective_date__gt=c.effective_date,
                        ).exists():
                            raise UpdateError(
                                "Bu varlık için daha sonraki bir tarihte kayıt var; geçmiş tarihe ekleme yerine 'Yeni toplam' kullanın."
                            )
                        latest = HoldingObservation.objects.filter(
                            account=account, asset_id=asset_id, successor__isnull=True,
                            effective_date__lte=c.effective_date,
                        ).order_by("-effective_date", "-recorded_at", "-pk").first()
                        with localcontext() as context:
                            context.prec = 80
                            total_quantity = (latest.quantity if latest else Decimal(0)) + quantity
                        try:
                            total_quantity = parse_quantity(total_quantity)
                            if account.unit != "gold" and _amount_to_minor(total_quantity, PROTOTYPE_SCALE) > MAX_MINOR:
                                raise ValueError("overflow")
                        except ValueError:
                            raise UpdateError("Toplam miktar desteklenen sınırı aşıyor.") from None
                        tip = latest if latest and latest.effective_date == c.effective_date else None
                        holding_reason = reason
                        if tip and not holding_reason:
                            holding_reason = f"Ekleme (+{quantity_text(quantity)} {assets[asset_id].label})"[:200]
                        held.append(HoldingObservation.objects.create(
                            asset_id=asset_id, quantity=total_quantity, supersedes=tip,
                            **{**row, "reason": holding_reason},
                        ))
                    else:
                        tip = _supersede(HoldingObservation, reason, account=account, asset_id=asset_id,
                                         effective_date=c.effective_date)
                        held.append(HoldingObservation.objects.create(
                            asset_id=asset_id, quantity=quantity, supersedes=tip, **row))
                        if tip is not None:
                            superseded_batches = HoldingObservation.objects.filter(
                                owner=owner, account=account, effective_date=c.effective_date, successor__isnull=False,
                            ).values("batch_id")
                            SavingsMovement.objects.filter(
                                owner=owner, account=account, effective_date=c.effective_date,
                                withdrawn_at__isnull=True, batch_id__in=superseded_batches,
                            ).update(withdrawn_at=instant)
                if movement is not None:
                    m_kind, m_amount, counter_id = movement
                    movements.append(SavingsMovement.objects.create(
                        owner=owner, account=account, batch=batch, kind=m_kind,
                        amount=m_amount, effective_date=c.effective_date,
                        counter_account_id=counter_id, recorded_at=instant,
                    ))
                account.version += 1
                account.save(update_fields=["version"])
            return UpdateResult(batch, written, True, held, movements)
    except IntegrityError:
        existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
        if existing and fingerprint:
            return _update_replay(existing, fingerprint)
        raise
    except OperationalError as error:
        _busy_or_raise(error)


MONEY_FLOW_DIRECTIONS = ("add", "withdraw")
UNDO_REASON = "Geri al"
EXCESS_WITHDRAWAL_MESSAGE = "Çekilecek tutar bakiyeden büyük olamaz."
FLOW_MOVEMENT_LABELS = {
    "contribution": "Para eklendi",
    "withdrawal": "Para çekildi",
    "internal_in": "Transfer (gelen)",
    "internal_out": "Transfer (giden)",
}


@dataclass(frozen=True)
class MoneyFlowResult:
    batch: UpdateBatch
    observation: object  # BalanceObservation or HoldingObservation
    movement: SavingsMovement | None
    created: bool


def _parse_flow_amount(unit, amount):
    if unit == "gold":
        try:
            quantity = parse_quantity(amount)
        except ValueError:
            raise UpdateError(
                "Sıfırdan büyük bir gram miktarı girin (en fazla 8 ondalık basamak, nokta kullanın)."
            ) from None
        if quantity <= 0:
            raise UpdateError("Sıfırdan büyük bir gram miktarı girin.")
        return None, quantity
    try:
        minor = parse_money_minor(amount, unit)
    except ValueError:
        raise UpdateError(
            "Sıfırdan büyük bir tutar girin (en fazla 2 ondalık basamak, nokta kullanın)."
        ) from None
    if minor <= 0:
        raise UpdateError("Sıfırdan büyük bir tutar girin.")
    with localcontext() as context:
        context.prec = 80
        quantity = Decimal(minor).scaleb(-PROTOTYPE_SCALE)
    return minor, quantity


def _money_flow_replay(batch, fingerprint, movement=None):
    if batch.fingerprint != fingerprint:
        raise UpdateError("Bu gönderim daha önce farklı bilgilerle kullanıldı. Formu yeniden açın.", "key_conflict")
    observation = batch.observations.first() or batch.holdings.first()
    return MoneyFlowResult(batch, observation, movement if movement is not None else batch.movements.first(), False)


class _FlowRuleFailure(UpdateError):
    def __init__(self, failure_code, message):
        super().__init__(message, "invalid")
        self.failure_code = failure_code


def _current_flow_observation(owner, account, preferences, effective_day, *, fail_on_owner_balance=False):
    currency_ok = preferences is not None and (
        preferences.reporting_currency in SUPPORTED_CURRENCIES
        and preferences.minor_unit_scale == PROTOTYPE_SCALE
    )
    if not currency_ok:
        raise _FlowRuleFailure("unknown_balance", "Hesabın güncel bakiyesi bilinmiyor; işlem kaydedilemez.")
    if fail_on_owner_balance and (
        BalanceObservation.objects.filter(
            account=account, origin="owner", effective_date__gte=effective_day,
        ).exists()
        or HoldingObservation.objects.filter(
            account=account, origin="owner", effective_date__gte=effective_day,
        ).exists()
    ):
        raise _FlowRuleFailure("owner_balance", "Bu tarih veya sonrasında kaydedilmiş bakiye var.")
    if (BalanceObservation.objects.filter(account=account, successor__isnull=True, effective_date__gt=effective_day).exists()
            or HoldingObservation.objects.filter(account=account, successor__isnull=True, effective_date__gt=effective_day).exists()):
        raise _FlowRuleFailure("later_record", "Bu hesapta bugünden sonraki bir tarihe ait kayıt var; işlem kaydedilemez.")
    is_reporting = account.unit == preferences.reporting_currency
    if is_reporting:
        current = BalanceObservation.objects.filter(
            account=account, successor__isnull=True, effective_date__lte=effective_day,
        ).order_by("-effective_date", "-recorded_at", "-pk").first()
        if current is None:
            raise _FlowRuleFailure("unknown_balance", "Hesabın güncel bakiyesi bilinmiyor; işlem kaydedilemez.")
        return True, None, current
    asset = Asset.objects.filter(owner=owner, **account_asset_spec(account.unit)).first()
    current = None if asset is None else HoldingObservation.objects.filter(
        account=account, asset=asset, successor__isnull=True, effective_date__lte=effective_day,
    ).order_by("-effective_date", "-recorded_at", "-pk").first()
    if current is None:
        raise _FlowRuleFailure("unknown_balance", "Hesabın güncel bakiyesi bilinmiyor; işlem kaydedilemez.")
    return False, asset, current


RECURRING_OCCURRENCE_NAMESPACE = UUID("7d4a5d2e-9b1c-4f3a-8e6b-1c2d3e4f5a6b")
RECURRING_DIRECTION_LABELS = {"add": "Para girişi", "withdraw": "Para çıkışı"}
FAILURE_REASON_LABELS = {
    "unknown_balance": "Güncel bakiye bilinmediği için işlenemedi.",
    "owner_balance": "Bu tarih veya sonrasında kaydedilmiş bakiye olduğu için işlenemedi.",
    "later_record": "Bu tarihten sonra kayıtlı işlem olduğu için işlenemedi.",
    "excess": "Bakiye yetersiz olduğu için işlenemedi.",
    "overflow": "Yeni bakiye desteklenen sınırı aştığı için işlenemedi.",
    "key_conflict": "Kayıt anahtarı çakıştığı için işlenemedi.",
}
STALE_FLOW_MESSAGE = "Tekrarlayan akış başka bir güncellemeyle değişti. Formu aşağıdaki bağlantıyla yeniden açıp tekrar deneyin."


@dataclass(frozen=True)
class RecurringFlowResult:
    flow: RecurringFlow
    created: bool


def _clean_flow_name(value):
    try:
        return clean_flow_name(value)
    except ValueError as error:
        raise UpdateError(str(error)) from None


def _clean_flow_schedule(weekday, month_day):
    if (weekday is None) == (month_day is None):
        raise UpdateError("Haftalık veya aylık tek bir sıklık seçin.")
    if weekday is not None:
        if type(weekday) is not int or not 1 <= weekday <= 7:
            raise UpdateError("Geçerli bir haftanın günü seçin.")
        return weekday, None
    if type(month_day) is not int or not 1 <= month_day <= 28:
        raise UpdateError("Ayın günü 1 ile 28 arasında olmalıdır.")
    return None, month_day


def _flow_pending_dates(flow, last_due, today):
    after = flow.schedule_after
    if flow.start_date > date.min:
        start_minus_one = flow.start_date - timedelta(days=1)
        if start_minus_one > after:
            after = start_minus_one
    if last_due is not None and last_due > after:
        after = last_due
    return recurring_due_dates(after, today, weekday=flow.weekday, month_day=flow.month_day)


def _apply_money_flow(
    owner, account, preferences, *,
    direction, amount_minor, amount_decimal,
    effective_day, origin, submission_key, fingerprint, reason, instant,
    fail_on_owner_balance=False, check_key_conflict=False,
):
    """Shared BR-025/BR-026 balance calculation and write; decides every failure before writing."""
    is_reporting, asset, current = _current_flow_observation(
        owner, account, preferences, effective_day, fail_on_owner_balance=fail_on_owner_balance,
    )
    if is_reporting:
        new_minor = current.cash_minor + amount_minor if direction == "add" else current.cash_minor - amount_minor
        if new_minor < 0:
            raise _FlowRuleFailure("excess", EXCESS_WITHDRAWAL_MESSAGE)
        if new_minor > MAX_MINOR:
            raise _FlowRuleFailure("overflow", "Yeni bakiye desteklenen sınırı aşıyor.")
        new_quantity = None
    else:
        new_minor = None
        with localcontext() as context:
            context.prec = 80
            new_quantity = (
                current.quantity + amount_decimal
                if direction == "add"
                else current.quantity - amount_decimal
            )
        if new_quantity < 0:
            raise _FlowRuleFailure("excess", EXCESS_WITHDRAWAL_MESSAGE)
        try:
            new_quantity = parse_quantity(new_quantity)
            if account.unit != "gold" and _amount_to_minor(new_quantity, PROTOTYPE_SCALE) > MAX_MINOR:
                raise ValueError("overflow")
        except ValueError:
            raise _FlowRuleFailure("overflow", "Yeni bakiye desteklenen sınırı aşıyor.") from None
    if check_key_conflict and UpdateBatch.objects.filter(owner=owner, submission_key=submission_key).exists():
        raise _FlowRuleFailure("key_conflict", "Kayıt anahtarı çakıştı.")
    batch = UpdateBatch.objects.create(
        owner=owner, submission_key=submission_key, fingerprint=fingerprint, recorded_at=instant,
    )
    tip = current if current.effective_date == effective_day else None
    obs_reason = reason if tip is not None else ""
    if is_reporting:
        observation = BalanceObservation.objects.create(
            owner=owner, account=account, batch=batch, cash_minor=new_minor,
            effective_date=effective_day, recorded_at=instant,
            supersedes=tip, reason=obs_reason, origin=origin,
        )
    else:
        observation = HoldingObservation.objects.create(
            owner=owner, account=account, asset=asset, batch=batch, quantity=new_quantity,
            effective_date=effective_day, recorded_at=instant,
            supersedes=tip, reason=obs_reason, origin=origin,
        )
    movement = SavingsMovement.objects.create(
        owner=owner, account=account, batch=batch,
        kind="contribution" if direction == "add" else "withdrawal",
        amount=amount_decimal, effective_date=effective_day, recorded_at=instant,
    )
    account.version += 1
    account.save(update_fields=["version"])
    return batch, observation, movement


def resolve_due_occurrences(owner, *, clock=utc_now):
    """BR-026: resolve all pending recurring due dates through owner's local today."""
    require_owner(owner)
    instant = _aware_utc(clock)
    try:
        preferences = UserSettings.objects.filter(owner=owner).first()
        today = owner_today(preferences, instant)
        active_flows = list(
            RecurringFlow.objects.filter(
                owner=owner, stopped_at__isnull=True, account__archived_at__isnull=True,
            ).annotate(last_due=Max("occurrences__due_date"))
        )
        account_ids = sorted({
            flow.account_id for flow in active_flows
            if _flow_pending_dates(flow, flow.last_due, today)
        })
        if not account_ids:
            return []
        resolved = []
        for account_id in account_ids:
            with transaction.atomic():
                account = Account.objects.select_for_update().filter(owner=owner, pk=account_id).first()
                if account is None or account.archived_at is not None:
                    continue
                preferences = UserSettings.objects.filter(owner=owner).first()
                today = owner_today(preferences, instant)
                flows = list(
                    RecurringFlow.objects.filter(
                        owner=owner, account=account, stopped_at__isnull=True,
                    ).annotate(last_due=Max("occurrences__due_date")).order_by("pk")
                )
                pending = []
                for flow in flows:
                    for due_date in _flow_pending_dates(flow, flow.last_due, today):
                        pending.append((due_date, 0 if flow.direction == "add" else 1, flow.pk, flow))
                pending.sort(key=lambda item: (item[0], item[1], item[2]))
                for due_date, _, _, flow in pending:
                    amount_minor, amount_decimal = _parse_flow_amount(account.unit, quantity_text(flow.amount))
                    occ_key = uuid5(RECURRING_OCCURRENCE_NAMESPACE, f"{flow.pk}:{due_date.isoformat()}")
                    occ_fingerprint = _fingerprint({
                        "kind": "recurring_occurrence",
                        "flow": flow.pk,
                        "due_date": due_date.isoformat(),
                        "direction": flow.direction,
                        "amount": quantity_text(amount_decimal),
                    })
                    try:
                        batch, _, _ = _apply_money_flow(
                            owner, account, preferences,
                            direction=flow.direction,
                            amount_minor=amount_minor,
                            amount_decimal=amount_decimal,
                            effective_day=due_date,
                            origin="automatic",
                            submission_key=occ_key,
                            fingerprint=occ_fingerprint,
                            reason="Otomatik",
                            instant=instant,
                            fail_on_owner_balance=True,
                            check_key_conflict=True,
                        )
                    except _FlowRuleFailure as failure:
                        occ = RecurringOccurrence.objects.create(
                            owner=owner, flow=flow, due_date=due_date,
                            status="failed", failure_code=failure.failure_code,
                            resolved_at=instant, name=flow.name,
                            direction=flow.direction, amount=amount_decimal,
                            posting_batch=None, undo_batch=None,
                        )
                    else:
                        occ = RecurringOccurrence.objects.create(
                            owner=owner, flow=flow, due_date=due_date,
                            status="posted", failure_code="",
                            resolved_at=instant, name=flow.name,
                            direction=flow.direction, amount=amount_decimal,
                            posting_batch=batch, undo_batch=None,
                        )
                    Notification.objects.create(
                        owner=owner,
                        kind="recurring_failed" if occ.status == "failed" else "recurring_posted",
                        occurrence=occ,
                        created_at=instant,
                    )
                    resolved.append(occ)
        return resolved
    except OperationalError as error:
        _busy_or_raise(error)


NOTIFICATION_PAGE_SIZE = 50
NOTIFICATION_RESULT_LABELS = {
    "recurring_posted": "Otomatik olarak işlendi.",
    "recurring_failed": "Otomatik işlem gerçekleştirilemedi.",
}


def unread_notification_count(owner):
    """Owner-scoped unread notification count in one COUNT query."""
    require_owner(owner)
    try:
        return Notification.objects.filter(owner=owner, read_at__isnull=True).count()
    except OperationalError as error:
        _busy_or_raise(error)


def notification_list(owner, *, page=1, clock=utc_now):
    """Owner-scoped paginated notifications, newest first; resolves due occurrences first."""
    require_owner(owner)
    _resolve_for_read(owner, clock=clock)
    try:
        with transaction.atomic():
            preferences = UserSettings.objects.filter(owner=owner).first()
            zone = ZoneInfo(_owner_zone_name(preferences))
            qs = (
                Notification.objects.filter(owner=owner)
                .select_related("occurrence", "occurrence__flow__account")
                .order_by("-pk")
            )
            paginator = Paginator(qs, NOTIFICATION_PAGE_SIZE)
            try:
                page_num = int(page)
            except (TypeError, ValueError):
                page_num = 1
            if page_num < 1:
                page_num = 1
            elif page_num > paginator.num_pages:
                page_num = paginator.num_pages
            page_obj = paginator.page(page_num)
            rows = list(page_obj.object_list)
            latest_id = max((row.pk for row in rows), default=None)
            has_unread = (
                latest_id is not None
                and Notification.objects.filter(
                    owner=owner, read_at__isnull=True, pk__lte=latest_id,
                ).exists()
            )
    except OperationalError as error:
        _busy_or_raise(error)
    items = []
    for notif in rows:
        occ = notif.occurrence
        account = occ.flow.account
        is_failed = notif.kind == "recurring_failed"
        items.append({
            "id": notif.pk,
            "kind": notif.kind,
            "is_read": notif.read_at is not None,
            "read_at": notif.read_at,
            "created_at": notif.created_at,
            "created_local": notif.created_at.astimezone(zone).strftime("%Y-%m-%d %H:%M"),
            "account_id": account.pk,
            "account_name": account.name,
            "flow_name": occ.name,
            "direction": occ.direction,
            "direction_label": RECURRING_DIRECTION_LABELS[occ.direction],
            "amount": occ.amount,
            "amount_display": _format_flow_amount(account.unit, occ.amount),
            "unit_label": ACCOUNT_UNITS[account.unit],
            "due_date": occ.due_date,
            "result_text": NOTIFICATION_RESULT_LABELS[notif.kind],
            "failure_reason": FAILURE_REASON_LABELS.get(occ.failure_code, "İşlenemedi.") if is_failed else "",
            "is_undone": occ.status == "undone",
        })
    return {
        "notifications": items,
        "page": page_obj.number,
        "num_pages": paginator.num_pages,
        "has_previous": page_obj.has_previous(),
        "has_next": page_obj.has_next(),
        "previous_page": page_obj.previous_page_number() if page_obj.has_previous() else None,
        "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
        "total_count": paginator.count,
        "latest_id": latest_id,
        "has_unread": has_unread,
    }


def mark_notification_read(owner, notification_id, *, clock=utc_now):
    """Mark one owned notification read; foreign/missing -> not_found; already read -> unchanged."""
    require_owner(owner)
    if type(notification_id) is not int or notification_id < 1:
        raise UpdateError("Bildirim bulunamadı.", "not_found")
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            notif = Notification.objects.select_for_update().filter(
                owner=owner, pk=notification_id,
            ).first()
            if notif is None:
                raise UpdateError("Bildirim bulunamadı.", "not_found")
            if notif.read_at is not None:
                return notif
            Notification.objects.filter(
                pk=notif.pk, owner=owner, read_at__isnull=True,
            ).update(read_at=instant)
            notif.refresh_from_db()
            return notif
    except OperationalError as error:
        _busy_or_raise(error)


def mark_notifications_read(owner, *, up_to_id, clock=utc_now):
    """Mark the owner's unread notifications up to up_to_id as read; returns count updated."""
    require_owner(owner)
    if type(up_to_id) is not int or up_to_id < 1:
        raise UpdateError("Geçersiz bildirim bilgisi.", "invalid")
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            return Notification.objects.filter(
                owner=owner, read_at__isnull=True, pk__lte=up_to_id,
            ).update(read_at=instant)
    except OperationalError as error:
        _busy_or_raise(error)


def _resolve_for_read(owner, *, clock=utc_now):
    """False when the database was busy, so balances may still miss a due flow."""
    try:
        resolve_due_occurrences(owner, clock=clock)
    except UpdateError as error:
        if error.code != "busy":
            raise
        return False
    return True


def prepare_read(owner, *, clock=utc_now):
    """What a page visit brings up to date before its reads: due flows (BR-026), prices (FR-055), history (FR-015)."""
    _resolve_for_read(owner, clock=clock)
    refresh_prices(owner, clock=clock)
    # A price round takes seconds, so the day may have changed: the flows of the saved day must be posted first.
    # Not one instant for all steps: a flow posted above would then look as new as the round (see _must_wait).
    instant = _aware_utc(clock)
    if _resolve_for_read(owner, clock=lambda: instant):
        capture_snapshots(owner, clock=lambda: instant)


def _flow_replay(existing, fingerprint):
    if existing.fingerprint != fingerprint:
        raise UpdateError("Bu gönderim daha önce farklı bilgilerle kullanıldı. Formu yeniden açın.", "key_conflict")
    return RecurringFlowResult(existing, False)


def create_recurring_flow(
    owner, *, account_id, name, direction, amount, weekday, month_day, start_date,
    submission_key, clock=utc_now,
):
    """BR-026: create a weekly or monthly recurring flow on an active owned account."""
    require_owner(owner)
    if type(account_id) is not int:
        raise UpdateError("Hesap bulunamadı.", "not_found")
    name = _clean_flow_name(name)
    if direction not in MONEY_FLOW_DIRECTIONS:
        raise UpdateError("Geçerli bir akış yönü seçin.")
    weekday, month_day = _clean_flow_schedule(weekday, month_day)
    if type(start_date) is not date:
        raise UpdateError("Geçerli bir başlangıç tarihi girin.")
    try:
        key = UUID(str(submission_key))
    except (ValueError, TypeError, AttributeError):
        raise UpdateError("Güncelleme bilgileri geçersiz.") from None
    resolve_due_occurrences(owner, clock=clock)
    fingerprint = None
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            account = Account.objects.select_for_update().filter(owner=owner, pk=account_id).first()
            if account is None:
                raise UpdateError("Hesap bulunamadı.", "not_found")
            _, amount_decimal = _parse_flow_amount(account.unit, amount)
            fingerprint = _fingerprint({
                "kind": "recurring_flow_create",
                "account": account.pk,
                "name": name,
                "direction": direction,
                "amount": quantity_text(amount_decimal),
                "weekday": weekday,
                "month_day": month_day,
                "start_date": start_date.isoformat(),
            })
            existing = RecurringFlow.objects.filter(owner=owner, submission_key=key).first()
            if existing:
                return _flow_replay(existing, fingerprint)
            if account.archived_at is not None:
                raise UpdateError("Arşivlenmiş hesapta tekrarlayan akış oluşturulamaz.", "archived")
            preferences = UserSettings.objects.filter(owner=owner).first()
            today = owner_today(preferences, instant)
            flow = RecurringFlow.objects.create(
                owner=owner, account=account, name=name, direction=direction,
                amount=amount_decimal, weekday=weekday, month_day=month_day,
                start_date=start_date, schedule_after=today,
                created_at=instant, submission_key=key, fingerprint=fingerprint,
            )
            return RecurringFlowResult(flow, True)
    except IntegrityError:
        existing = RecurringFlow.objects.filter(owner=owner, submission_key=key).first()
        if existing and fingerprint:
            return _flow_replay(existing, fingerprint)
        raise
    except OperationalError as error:
        _busy_or_raise(error)


def update_recurring_flow(
    owner, *, flow_id, expected_version, name, direction, amount, weekday, month_day, start_date,
    clock=utc_now,
):
    """BR-026: edit an active recurring flow; earlier due dates resolve with the old definition first."""
    require_owner(owner)
    if type(flow_id) is not int or type(expected_version) is not int or expected_version < 1:
        raise UpdateError("Güncelleme bilgileri geçersiz.")
    name = _clean_flow_name(name)
    if direction not in MONEY_FLOW_DIRECTIONS:
        raise UpdateError("Geçerli bir akış yönü seçin.")
    weekday, month_day = _clean_flow_schedule(weekday, month_day)
    if type(start_date) is not date:
        raise UpdateError("Geçerli bir başlangıç tarihi girin.")
    resolve_due_occurrences(owner, clock=clock)
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            flow_ref = RecurringFlow.objects.filter(owner=owner, pk=flow_id).values("account_id").first()
            if flow_ref is None:
                raise UpdateError("Tekrarlayan akış bulunamadı.", "not_found")
            account = Account.objects.select_for_update().filter(owner=owner, pk=flow_ref["account_id"]).first()
            flow = RecurringFlow.objects.select_for_update().filter(owner=owner, pk=flow_id).first()
            if account is None or flow is None:
                raise UpdateError("Tekrarlayan akış bulunamadı.", "not_found")
            _, amount_decimal = _parse_flow_amount(account.unit, amount)
            if account.archived_at is not None:
                raise UpdateError("Arşivlenmiş hesapta tekrarlayan akış düzenlenemez.", "archived")
            if flow.stopped_at is not None:
                raise UpdateError("Durdurulmuş tekrarlayan akış düzenlenemez.", "invalid")
            matches = (
                flow.name == name
                and flow.direction == direction
                and flow.amount == amount_decimal
                and flow.weekday == weekday
                and flow.month_day == month_day
                and flow.start_date == start_date
            )
            if flow.version != expected_version:
                if matches:
                    return flow
                raise UpdateError(STALE_FLOW_MESSAGE, "stale")
            if matches:
                return flow
            preferences = UserSettings.objects.filter(owner=owner).first()
            today = owner_today(preferences, instant)
            flow.name = name
            flow.direction = direction
            flow.amount = amount_decimal
            flow.weekday = weekday
            flow.month_day = month_day
            flow.start_date = start_date
            flow.schedule_after = today
            flow.version += 1
            flow.save(update_fields=[
                "name", "direction", "amount", "weekday", "month_day",
                "start_date", "schedule_after", "version",
            ])
            return flow
    except OperationalError as error:
        _busy_or_raise(error)


def stop_recurring_flow(owner, *, flow_id, expected_version, clock=utc_now):
    """BR-026: stop a recurring flow; earlier due dates resolve first; matching-state replays."""
    require_owner(owner)
    if type(flow_id) is not int or type(expected_version) is not int or expected_version < 1:
        raise UpdateError("Güncelleme bilgileri geçersiz.")
    resolve_due_occurrences(owner, clock=clock)
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            flow_ref = RecurringFlow.objects.filter(owner=owner, pk=flow_id).values("account_id").first()
            if flow_ref is None:
                raise UpdateError("Tekrarlayan akış bulunamadı.", "not_found")
            account = Account.objects.select_for_update().filter(owner=owner, pk=flow_ref["account_id"]).first()
            flow = RecurringFlow.objects.select_for_update().filter(owner=owner, pk=flow_id).first()
            if account is None or flow is None:
                raise UpdateError("Tekrarlayan akış bulunamadı.", "not_found")
            if flow.stopped_at is not None:
                return flow
            if account.archived_at is not None:
                raise UpdateError("Arşivlenmiş hesapta tekrarlayan akış durdurulamaz.", "archived")
            if flow.version != expected_version:
                raise UpdateError(STALE_FLOW_MESSAGE, "stale")
            flow.stopped_at = instant
            flow.version += 1
            flow.save(update_fields=["stopped_at", "version"])
            return flow
    except OperationalError as error:
        _busy_or_raise(error)


def _format_flow_amount(unit, amount):
    if unit == "gold":
        return f"{quantity_text(amount)} {ACCOUNT_UNITS['gold']}"
    return f"{format_minor(_amount_to_minor(amount, PROTOTYPE_SCALE))} {ACCOUNT_UNITS[unit]}"


def _schedule_label(weekday, month_day):
    if weekday is not None:
        return f"Her hafta {WEEKDAY_LABELS[weekday]}"
    return f"Her ayın {month_day}. günü"


def _next_due_date(flow, last_due, today):
    after = max(flow.schedule_after, today)
    if flow.start_date > date.min:
        start_minus_one = flow.start_date - timedelta(days=1)
        if start_minus_one > after:
            after = start_minus_one
    if last_due is not None and last_due > after:
        after = last_due
    through = date.max if (date.max - after).days < 32 else after + timedelta(days=32)
    dates = recurring_due_dates(after, through, weekday=flow.weekday, month_day=flow.month_day)
    return dates[0] if dates else None


def account_recurring_flows(owner, account_id, *, clock=utc_now):
    """Owner-scoped recurring flows (active first, then stopped) and failed occurrences newest first."""
    require_owner(owner)
    if type(account_id) is not int:
        raise UpdateError("Hesap bulunamadı.", "not_found")
    _resolve_for_read(owner, clock=clock)
    with transaction.atomic():
        account = Account.objects.filter(owner=owner, pk=account_id).first()
        if account is None:
            raise UpdateError("Hesap bulunamadı.", "not_found")
        preferences = UserSettings.objects.filter(owner=owner).first()
        today = owner_today(preferences, _aware_utc(clock))
        flows = list(
            RecurringFlow.objects.filter(owner=owner, account=account)
            .annotate(last_due=Max("occurrences__due_date"))
            .order_by("pk")
        )
        failed_rows = list(
            RecurringOccurrence.objects.filter(owner=owner, flow__account=account, status="failed")
            .order_by("-due_date", "-resolved_at", "-pk")
        )
    is_archived = account.archived_at is not None
    active = []
    stopped = []
    for flow in flows:
        is_stopped = flow.stopped_at is not None
        item = {
            "id": flow.pk,
            "name": flow.name,
            "direction": flow.direction,
            "direction_label": RECURRING_DIRECTION_LABELS[flow.direction],
            "amount": flow.amount,
            "amount_display": _format_flow_amount(account.unit, flow.amount),
            "unit_label": ACCOUNT_UNITS[account.unit],
            "schedule_label": _schedule_label(flow.weekday, flow.month_day),
            "weekday": flow.weekday,
            "month_day": flow.month_day,
            "start_date": flow.start_date,
            "next_due_date": None if (is_stopped or is_archived) else _next_due_date(flow, flow.last_due, today),
            "is_stopped": is_stopped,
            "stopped_at": flow.stopped_at,
            "version": flow.version,
        }
        (stopped if is_stopped else active).append(item)
    stopped.sort(key=lambda item: (item["stopped_at"], item["id"]), reverse=True)
    failed = [
        {
            "id": occ.pk,
            "flow_id": occ.flow_id,
            "due_date": occ.due_date,
            "name": occ.name,
            "direction": occ.direction,
            "direction_label": RECURRING_DIRECTION_LABELS[occ.direction],
            "amount": occ.amount,
            "amount_display": _format_flow_amount(account.unit, occ.amount),
            "failure_code": occ.failure_code,
            "reason": FAILURE_REASON_LABELS.get(occ.failure_code, "İşlenemedi."),
            "resolved_at": occ.resolved_at,
        }
        for occ in failed_rows
    ]
    return {
        "active": active,
        "stopped": stopped,
        "flows": active + stopped,
        "failed": failed,
    }


def record_money_flow(owner, *, account_id, expected_version, direction, amount, submission_key, clock=utc_now):
    """BR-025 / DEC-048: add or withdraw in the account's unit, atomically with its movement."""
    require_owner(owner)
    if (type(account_id) is not int or type(expected_version) is not int
            or expected_version < 1 or direction not in MONEY_FLOW_DIRECTIONS):
        raise UpdateError("Güncelleme bilgileri geçersiz.")
    key = UUID(str(submission_key))
    resolve_due_occurrences(owner, clock=clock)
    fingerprint = None
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            account = Account.objects.select_for_update().filter(owner=owner, pk=account_id).first()
            if account is None:
                raise UpdateError("Hesap bulunamadı.", "not_found")
            amount_minor, amount_decimal = _parse_flow_amount(account.unit, amount)
            fingerprint = _fingerprint({
                "kind": "money_flow",
                "account": account.pk,
                "version": expected_version,
                "direction": direction,
                "amount": quantity_text(amount_decimal),
            })
            existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
            if existing:
                return _money_flow_replay(existing, fingerprint)
            if account.archived_at is not None:
                raise UpdateError("Arşivlenmiş hesapta para akışı kaydedilemez.", "archived")
            if account.version != expected_version:
                raise UpdateError(STALE_ACCOUNT_MESSAGE, "stale")
            preferences = UserSettings.objects.filter(owner=owner).first()
            today = owner_today(preferences, instant)
            batch, observation, movement = _apply_money_flow(
                owner, account, preferences,
                direction=direction,
                amount_minor=amount_minor,
                amount_decimal=amount_decimal,
                effective_day=today,
                origin="derived",
                submission_key=key,
                fingerprint=fingerprint,
                reason="Para ekle" if direction == "add" else "Para çek",
                instant=instant,
            )
            return MoneyFlowResult(batch, observation, movement, True)
    except IntegrityError:
        existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
        if existing and fingerprint:
            return _money_flow_replay(existing, fingerprint)
        raise
    except OperationalError as error:
        _busy_or_raise(error)


def undo_money_flow(owner, *, movement_id, expected_version, submission_key, clock=utc_now):
    """DEC-047 Geri al: withdraw an active contribution/withdrawal once and reverse its balance effect."""
    require_owner(owner)
    if type(movement_id) is not int or type(expected_version) is not int or expected_version < 1:
        raise UpdateError("Güncelleme bilgileri geçersiz.")
    key = UUID(str(submission_key))
    resolve_due_occurrences(owner, clock=clock)
    fingerprint = _fingerprint({
        "kind": "money_flow_undo",
        "movement": movement_id,
        "version": expected_version,
    })
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            movement = SavingsMovement.objects.filter(owner=owner, pk=movement_id).first()
            if movement is None:
                raise UpdateError("İşlem bulunamadı.", "not_found")
            account = Account.objects.select_for_update().filter(owner=owner, pk=movement.account_id).first()
            if account is None:
                raise UpdateError("İşlem bulunamadı.", "not_found")
            movement = SavingsMovement.objects.get(owner=owner, pk=movement_id)
            existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
            if existing:
                return _money_flow_replay(existing, fingerprint, movement=movement)
            if movement.kind not in ("contribution", "withdrawal"):
                raise UpdateError("Yalnızca para ekleme ve çekme işlemleri geri alınabilir.", "invalid")
            if account.archived_at is not None:
                raise UpdateError("Arşivlenmiş hesapta işlem geri alınamaz.", "archived")
            if movement.withdrawn_at is not None:
                raise UpdateError("Bu işlem zaten geri alındı.", "invalid")
            if account.version != expected_version:
                raise UpdateError(STALE_ACCOUNT_MESSAGE, "stale")
            occurrence = RecurringOccurrence.objects.select_for_update().filter(
                owner=owner, posting_batch_id=movement.batch_id,
            ).first()
            owner_recorded_since = (
                occurrence is not None
                and (
                    BalanceObservation.objects.filter(
                        account=account, origin="owner",
                        effective_date__gte=occurrence.due_date,
                        batch_id__gt=occurrence.posting_batch_id,
                    ).exists()
                    or HoldingObservation.objects.filter(
                        account=account, origin="owner",
                        effective_date__gte=occurrence.due_date,
                        batch_id__gt=occurrence.posting_batch_id,
                    ).exists()
                )
            )
            if not owner_recorded_since:
                preferences = UserSettings.objects.filter(owner=owner).first()
                today = owner_today(preferences, instant)
                is_reporting, asset, current = _current_flow_observation(owner, account, preferences, today)
                if is_reporting:
                    try:
                        m_minor = _amount_to_minor(movement.amount, PROTOTYPE_SCALE)
                    except ValueError:
                        raise UpdateError("İşlem tutarı geri alınamıyor.", "invalid") from None
                    new_minor = current.cash_minor - m_minor if movement.kind == "contribution" else current.cash_minor + m_minor
                    if new_minor < 0:
                        raise UpdateError("Bu işlem geri alınırsa bakiye negatif olur.")
                    if new_minor > MAX_MINOR:
                        raise UpdateError("Yeni bakiye desteklenen sınırı aşıyor.")
                else:
                    with localcontext() as context:
                        context.prec = 80
                        new_quantity = (
                            current.quantity - movement.amount
                            if movement.kind == "contribution"
                            else current.quantity + movement.amount
                        )
                    if new_quantity < 0:
                        raise UpdateError("Bu işlem geri alınırsa bakiye negatif olur.")
                    try:
                        new_quantity = parse_quantity(new_quantity)
                        if account.unit != "gold" and _amount_to_minor(new_quantity, PROTOTYPE_SCALE) > MAX_MINOR:
                            raise ValueError("overflow")
                    except ValueError:
                        raise UpdateError("Yeni bakiye desteklenen sınırı aşıyor.") from None
            updated = SavingsMovement.objects.filter(
                pk=movement.pk, owner=owner, withdrawn_at__isnull=True,
            ).update(withdrawn_at=instant)
            if updated != 1:
                raise UpdateError("Bu işlem zaten geri alındı.", "invalid")
            movement.refresh_from_db()
            batch = UpdateBatch.objects.create(
                owner=owner, submission_key=key, fingerprint=fingerprint, recorded_at=instant,
            )
            if owner_recorded_since:
                observation = None
            else:
                tip = current if current.effective_date == today else None
                if is_reporting:
                    observation = BalanceObservation.objects.create(
                        owner=owner, account=account, batch=batch, cash_minor=new_minor,
                        effective_date=today, recorded_at=instant,
                        supersedes=tip, reason=UNDO_REASON, origin="derived",
                    )
                else:
                    observation = HoldingObservation.objects.create(
                        owner=owner, account=account, asset=asset, batch=batch, quantity=new_quantity,
                        effective_date=today, recorded_at=instant,
                        supersedes=tip, reason=UNDO_REASON, origin="derived",
                    )
            if occurrence is not None:
                occurrence.status = "undone"
                occurrence.undo_batch = batch
                occurrence.save(update_fields=["status", "undo_batch"])
            account.version += 1
            account.save(update_fields=["version"])
            return MoneyFlowResult(batch, observation, movement, True)
    except IntegrityError:
        existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
        if existing:
            movement = SavingsMovement.objects.filter(owner=owner, pk=movement_id).first()
            return _money_flow_replay(existing, fingerprint, movement=movement)
        raise
    except OperationalError as error:
        _busy_or_raise(error)


def _asset_identity(kind, currency="", unit="", karat=0):
    valid = type(karat) is int and karat == 0 and (
        (kind == "currency" and currency in ASSET_CURRENCIES and unit == "")
        or (kind == "gold" and currency == "" and unit == "gram")
    )
    if not valid:
        raise UpdateError("Geçerli bir varlık seçin.")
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
                          amount=None, reason="", holdings=(), movement=None, clock=utc_now):
    """One account, with holdings given as (asset, quantity[, mode]); new assets roll back with a failure."""
    require_owner(owner)
    resolve_due_occurrences(owner, clock=clock)
    try:
        with transaction.atomic():
            # One creation order for every submission, so two of them cannot deadlock on the unique key.
            ordered = sorted(holdings, key=lambda item: _asset_identity(**item[0]))
            resolved = tuple(
                HoldingChange(get_or_create_asset(owner, **item[0]).pk, item[1],
                              item[2] if len(item) > 2 else "set")
                for item in ordered
            )
            return record_balance_update(owner, changes=[BalanceChange(
                account_id, expected_version, amount, effective_date, reason, resolved, movement,
            )], submission_key=submission_key, clock=clock)
    except OperationalError as error:
        _busy_or_raise(error)


def _amount_to_minor(amount, scale):
    """Exact Decimal major-unit amount to reporting-currency minor units; never rounds."""
    if not isinstance(amount, Decimal) or not amount.is_finite():
        raise ValueError("Movement amount must be a finite Decimal.")
    with localcontext() as context:
        context.prec = 80
        scaled = amount * (10 ** scale)
        integral = scaled.to_integral_value()
        if scaled != integral:
            raise ValueError("Movement amount is not integral in reporting-currency minor units.")
        return int(integral)


def _is_counted(movement):
    return movement.withdrawn_at is None and movement.kind not in INTERNAL_MOVEMENT_KINDS


def _interval_movements(owner, start, end):
    """Every movement of (start, end], undone ones too; a counted one with the price in effect on its date, or None."""
    movements = list(SavingsMovement.objects.filter(
        owner=owner, effective_date__gt=start, effective_date__lte=end,
    ).select_related("account").order_by("pk"))
    prices = {}
    if movements:
        for row in PriceObservation.objects.filter(
            owner=owner, successor__isnull=True, effective_date__lte=end,
        ).select_related("asset").order_by("-effective_date", "-recorded_at", "-pk"):
            unit = next((unit for unit in ACCOUNT_UNITS if _asset_matches_unit(row.asset, unit)), None)
            prices.setdefault(unit, []).append(row)
    return [
        (row, _current(prices.get(row.account.unit, ()), row.effective_date) if _is_counted(row) else None)
        for row in movements
    ]


def _net_of(movements, currency):
    """Net contributions of loaded movements; None when one of them has no usable value (BR-017, DEC-052)."""
    amounts = []
    for movement, price in movements:
        if not _is_counted(movement):
            continue
        if movement.account.unit == currency:
            amount = _amount_to_minor(movement.amount, currency_scale(currency))
        elif price is None or is_price_stale(price.effective_date, movement.effective_date):
            return None
        else:
            try:
                amount = holding_value_minor(movement.amount, price.unit_price, currency_scale(currency))
            except ValueError:
                return None
        if amount:  # a value below half a minor unit is a known zero
            amounts.append((movement.rule_kind, amount))
    try:
        return net_external_contributions(amounts)
    except ValueError:
        return None


def net_contributions(owner, *, start, end, clock=utc_now):
    """Net external contributions (contributions - withdrawals) with start < effective_date <= end; None if unknown."""
    require_owner(owner)
    if type(start) is not date or type(end) is not date:
        raise ValueError("A plain date is required.")
    _resolve_for_read(owner, clock=clock)
    movements = _interval_movements(owner, start, end)
    if not movements:
        return 0
    preferences = UserSettings.objects.filter(owner=owner).first()
    if preferences is None:
        raise ValueError("Reporting currency settings are missing.")
    return _net_of(movements, preferences.reporting_currency)


class CurrencyLockedError(ValueError):
    pass


def set_reporting_currency(owner, currency):
    """FR-002: allowed only before the owner has an account (PostgreSQL trigger enforces it too)."""
    require_owner(owner)
    currency = validate_currency(currency)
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


STALE_PRICE_MESSAGE = (
    "Bu varlığın fiyatı başka bir güncellemeyle değişti. "
    "Sayfayı aşağıdaki bağlantıyla yeniden açıp tekrar deneyin."
)
PRICE_CORRECTION_REASON = "Fiyat düzeltmesi"
FETCHED_PRICE_REASON = "API fiyatı"
PRICE_REFRESH_INTERVAL = timedelta(minutes=30)
PRICE_FORCE_INTERVAL = timedelta(seconds=60)
PRICE_HISTORY_LIMIT = 50
PRICE_REQUEST_DAYS = 366


@dataclass(frozen=True)
class PriceResult:
    batch: UpdateBatch
    price: PriceObservation
    created: bool


def _price_unit_label(asset):
    if asset.kind == "currency":
        return f"1 {asset.currency}"
    if asset.unit == "gram" and not asset.karat:
        return "1 gram altın"
    return f"1 {GOLD_UNITS[asset.unit]}" + (f" ({asset.karat} ayar)" if asset.karat else "")


def _price_replay(batch, fingerprint):
    if batch.fingerprint != fingerprint:
        raise UpdateError("Bu gönderim daha önce farklı bilgilerle kullanıldı. Formu yeniden açın.", "key_conflict")
    return PriceResult(batch, batch.prices.select_related("asset").first(), False)


def _priceable_assets(owner, reporting_currency, *, for_update=False):
    """Owner-scoped non-reporting assets with at least one holding observation."""
    has_holding = HoldingObservation.objects.filter(owner=owner, asset_id=OuterRef("pk"))
    qs = Asset.objects.select_for_update() if for_update else Asset.objects
    qs = qs.filter(owner=owner).filter(Exists(has_holding))
    if reporting_currency:
        qs = qs.exclude(kind="currency", currency=reporting_currency, unit="", karat=0)
    return qs


def _supported_currency(preferences):
    """The reporting currency, or None when the stored settings are missing or outside the MVP."""
    if (preferences is not None and preferences.reporting_currency in SUPPORTED_CURRENCIES
            and preferences.minor_unit_scale == PROTOTYPE_SCALE):
        return preferences.reporting_currency
    return None


def price_list(owner, *, clock=utc_now):
    """Owner-scoped non-reporting assets with any holding observation: latest eligible price and newest history."""
    require_owner(owner)
    instant = _aware_utc(clock)
    with transaction.atomic():
        preferences = UserSettings.objects.filter(owner=owner).first()
        today = owner_today(preferences, instant)
        zone = ZoneInfo(_owner_zone_name(preferences))
        reporting_currency = _supported_currency(preferences)
        assets = sorted(
            _priceable_assets(owner, reporting_currency),
            key=lambda a: (a.kind, a.currency, a.unit, a.karat, a.pk),
        )
        asset_ids = [a.pk for a in assets]
        latest_ids = {}
        current_by_asset = {}
        history_by_asset = {}
        if asset_ids:
            latest_ids = dict(
                PriceObservation.objects.filter(owner=owner, asset_id__in=asset_ids)
                .values("asset_id")
                .annotate(max_id=Max("pk"))
                .values_list("asset_id", "max_id")
            )
            eligible = PriceObservation.objects.filter(
                owner=owner, asset_id__in=asset_ids, successor__isnull=True, effective_date__lte=today,
            ).order_by("-effective_date", "-recorded_at", "-pk")
            for row in eligible:
                current_by_asset.setdefault(row.asset_id, row)
            # One row above the limit per asset tells whether older prices were left out.
            for row in PriceObservation.objects.filter(owner=owner, asset_id__in=asset_ids).annotate(
                replaced_by=F("successor__pk"), replaced_reason=F("successor__reason"),
                position=Window(RowNumber(), partition_by="asset_id",
                                order_by=("-effective_date", "-recorded_at", "-pk")),
            ).filter(position__lte=PRICE_HISTORY_LIMIT + 1).order_by("asset_id", "position"):
                superseded = row.replaced_by is not None
                history_by_asset.setdefault(row.asset_id, []).append({
                    "effective_date": row.effective_date,
                    "price": quantity_text(row.unit_price),
                    "source": PRICE_SOURCES[row.source],
                    "recorded_local": row.recorded_at.astimezone(zone).strftime("%Y-%m-%d %H:%M"),
                    "status": "Düzeltildi" if superseded else "Etkin",
                    # The reason is stored on the correcting row; show it on the price it replaced too.
                    "reason": row.replaced_reason if superseded else row.reason,
                })
    rows = []
    for asset in assets:
        current = current_by_asset.get(asset.pk)
        unit_label = _price_unit_label(asset)
        history = history_by_asset.get(asset.pk, [])
        rows.append({
            "asset_id": asset.pk,
            "label": unit_label,
            "asset_label": asset.label,
            "question": f"{unit_label} kaç {reporting_currency}?" if reporting_currency else unit_label,
            "price": quantity_text(current.unit_price) if current is not None else None,
            "effective_date": current.effective_date if current is not None else None,
            "source": PRICE_SOURCES[current.source] if current is not None else None,
            "stale": is_price_stale(current.effective_date, today) if current is not None else False,
            "fetched_today": current is not None and current.source == "api" and current.effective_date == today,
            "latest_id": latest_ids.get(asset.pk, 0),
            "history": history[:PRICE_HISTORY_LIMIT],
            "history_truncated": len(history) > PRICE_HISTORY_LIMIT,
        })
    checked_at, succeeded_at = (
        (preferences.prices_checked_at, preferences.prices_succeeded_at) if preferences is not None else (None, None))

    def local(moment):
        return moment.astimezone(zone).strftime("%Y-%m-%d %H:%M") if moment is not None else None

    return {
        "prices": rows, "currency": reporting_currency, "today": today,
        "fetchable": reporting_currency is not None and any(_provider_base(asset) for asset in assets),
        "checked_local": local(checked_at), "succeeded_local": local(succeeded_at),
        "round_unfinished": checked_at != succeeded_at,  # failed, or still running in another tab
    }


def _locked_price_tip(owner, reporting_currency, asset_id, day):
    """Lock one priceable asset, then read its active price of one date; (None, None) without the asset."""
    asset = _priceable_assets(owner, reporting_currency, for_update=True).filter(pk=asset_id).first()
    if asset is None:
        return None, None
    return asset, PriceObservation.objects.filter(
        owner=owner, asset=asset, effective_date=day, successor__isnull=True,
    ).first()


def _append_price(owner, asset, tip, *, price, day, source, reason, submission_key, fingerprint, instant):
    """Write one price under the asset lock; it replaces the active price of that date, if there is one."""
    batch = UpdateBatch.objects.create(
        owner=owner, submission_key=submission_key, fingerprint=fingerprint, recorded_at=instant,
    )
    observation = PriceObservation.objects.create(
        owner=owner, asset=asset, batch=batch, unit_price=price, effective_date=day, recorded_at=instant,
        supersedes=tip, reason=reason if tip is not None else "", source=source,
    )
    return PriceResult(batch, observation, True)


def record_price(
    owner, *, asset_id, expected_latest_id, unit_price, effective_date, submission_key, clock=utc_now,
):
    """FR-005 / DEC-049: record a dated positive exact unit price or same-date correction."""
    require_owner(owner)
    if type(asset_id) is not int or asset_id < 1:
        raise UpdateError("Varlık bulunamadı.", "not_found")
    if type(expected_latest_id) is not int or expected_latest_id < 0:
        raise UpdateError("Fiyat bilgileri geçersiz.")
    if type(effective_date) is not date:
        raise UpdateError("Geçerli bir tarih girin.")
    try:
        key = UUID(str(submission_key))
    except (ValueError, TypeError, AttributeError):
        raise UpdateError("Fiyat bilgileri geçersiz.") from None
    try:
        price = parse_decimal(unit_price)
        if price <= 0 or price >= MAX_QUANTITY:
            raise ValueError("out of range")
    except ValueError:
        raise UpdateError(
            "Sıfırdan büyük geçerli bir fiyat girin (ondalık için nokta kullanın, en fazla 8 ondalık basamak)."
        ) from None
    fingerprint = _fingerprint({
        "kind": "price_observation",
        "asset": asset_id,
        "expected_latest_id": expected_latest_id,
        "unit_price": quantity_text(price),
        "effective_date": effective_date.isoformat(),
    })
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            preferences = UserSettings.objects.filter(owner=owner).first()
            reporting_currency = _supported_currency(preferences)
            asset, tip = _locked_price_tip(owner, reporting_currency, asset_id, effective_date)
            if asset is None:
                raise UpdateError("Varlık bulunamadı.", "not_found")
            existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
            if existing:
                return _price_replay(existing, fingerprint)
            if reporting_currency is None:
                raise UpdateError("Mevcut para birimi ayarları desteklenmiyor. Fiyat kaydedilmedi.")
            today = owner_today(preferences, instant)
            if effective_date > today:
                raise UpdateError("Fiyat tarihi gelecekte olamaz.")
            # Before the staleness check: reopening the page would not make this date editable.
            if tip is not None and tip.source == "api":
                raise UpdateError("Bu tarih için API fiyatı kayıtlı; elle fiyat girilemez.", "api_price")
            current_latest_id = (
                PriceObservation.objects.filter(owner=owner, asset=asset)
                .aggregate(max_id=Max("pk"))["max_id"]
                or 0
            )
            if current_latest_id != expected_latest_id:
                raise UpdateError(STALE_PRICE_MESSAGE, "stale")
            if tip is not None and tip.unit_price == price:
                raise UpdateError("Bu tarih için aynı fiyat zaten kayıtlı.")
            return _append_price(
                owner, asset, tip, price=price, day=effective_date, source="manual",
                reason=PRICE_CORRECTION_REASON, submission_key=key, fingerprint=fingerprint, instant=instant,
            )
    except IntegrityError:
        existing = UpdateBatch.objects.filter(owner=owner, submission_key=key).first()
        if existing:
            return _price_replay(existing, fingerprint)
        raise
    except OperationalError as error:
        _busy_or_raise(error)


def _provider_base(asset):
    """Provider code of an MVP asset; None without a provider price, such as a gold coin."""
    if _asset_matches_unit(asset, "gold"):
        return price_provider.GOLD
    return asset.currency if _asset_matches_unit(asset, asset.currency) else None


def _price_dates_needed(owner, preferences, today):
    """Waiting history dates before today that lack a fresh price; older ones would exceed the provider's answer limit."""
    rows = _load_history(owner, preferences, today)

    def wants_price(position, day):
        if _lacks_price(position, day):
            return True
        # Emptied on that day: the point needs no price, but the withdrawal is valued with one (DEC-052).
        if position.asset is None or position.observation.quantity > 0 or position.observation.effective_date != day:
            return False
        price = _current(rows.prices.get(position.asset.pk, ()), day)
        return price is None or is_price_stale(price.effective_date, day)

    return [
        day for day in _pending_dates(rows)
        if (today - day).days <= PRICE_REQUEST_DAYS
        and any(wants_price(position, day) for _, positions in _value_date(rows, day) for position in positions)
    ]


def _save_fetched_price(owner, reporting_currency, asset_id, day, price, *, round_at, clock):
    """BR-027: append one fetched price; True written, False already active, None when a newer round has begun."""
    with transaction.atomic():
        asset, tip = _locked_price_tip(owner, reporting_currency, asset_id, day)
        # Under the lock: a newer round saves after this one, so a stalled answer cannot replace its price.
        if not UserSettings.objects.filter(owner=owner, prices_checked_at=round_at).exists():
            return None
        if asset is None or (tip is not None and tip.source == "api" and tip.unit_price == price):
            return False
        fingerprint = _fingerprint({
            "kind": "fetched_price",
            "asset": asset.pk,
            "unit_price": quantity_text(price),
            "effective_date": day.isoformat(),
        })
        # The lock and the active price above prevent repeats, so the key only has to be unique.
        _append_price(
            owner, asset, tip, price=price, day=day, source="api", reason=FETCHED_PRICE_REASON,
            submission_key=uuid4(), fingerprint=fingerprint, instant=_aware_utc(clock),
        )
        return True


def refresh_prices(owner, *, force=False, clock=utc_now):
    """FR-055: one price round per owner and interval; provider faults and a busy database never raise.

    Returns "failed" (a call or save failed, though earlier prices are kept, or an asset got no usable
    row and nothing was saved), "saved", "current" (every asset answered, nothing new), "recent" (no
    round inside the interval, or a newer one overtook this one) or None (nothing to fetch).
    Must run outside a transaction: the claim has to be committed before the network call.
    """
    require_owner(owner)
    if not settings.PRICE_PROVIDER:
        return None
    instant = _aware_utc(clock)
    try:
        own_settings = UserSettings.objects.filter(owner=owner)
        preferences = own_settings.first()
        reporting_currency = _supported_currency(preferences)
        if reporting_currency is None:
            return None
        assets = [
            (asset, base) for asset in _priceable_assets(owner, reporting_currency).order_by("kind", "currency", "pk")
            if (base := _provider_base(asset)) is not None
        ]
        if not assets:
            return None
        due = instant - (PRICE_FORCE_INTERVAL if force else PRICE_REFRESH_INTERVAL)
        # One conditional UPDATE: of two tabs only one gets the round, and a failed round waits as well.
        # A stamp further ahead than another tab could have made it means the clock was corrected backwards.
        if not own_settings.filter(
            Q(prices_checked_at__isnull=True) | Q(prices_checked_at__lte=due)
            | Q(prices_checked_at__gt=instant + PRICE_FORCE_INTERVAL),
        ).update(prices_checked_at=instant):
            return "recent"
        today = owner_today(preferences, instant)
        needed = _price_dates_needed(owner, preferences, today)
        window = timedelta(days=STALE_PRICE_DAYS)
        start = min([day - window for day in needed] + [today - timedelta(days=6)])
        fetched = []
        complete = True
        for asset, base in assets:
            try:
                rates = price_provider.fetch_rates(base, reporting_currency, start, today)
                prices = {day: price_provider.unit_price(asset.kind, rate)
                          for day, rate in rates.items() if day <= today}
            except price_provider.PriceProviderError:
                complete = False
                break
            fetched.append((asset, prices))
        to_save = []
        for asset, prices in fetched:
            # Today takes the newest row, a past date the newest one still fresh on it; each keeps its own date.
            days = {max(prices)} if prices else set()
            for needed_day in needed:
                fresh = [day for day in prices if needed_day - window <= day <= needed_day]
                days |= {max(fresh)} if fresh else set()
            to_save += [(asset.pk, day, prices[day]) for day in sorted(days)]
        saved = overtaken = False
        for asset_id, day, price in to_save:
            written = _save_fetched_price(
                owner, reporting_currency, asset_id, day, price, round_at=instant, clock=clock,
            )
            if written is None:
                overtaken = True
                break
            saved |= written
        if not complete:
            return "failed"
        # A valid empty answer counts here: the provider has nothing for those dates.
        if not own_settings.filter(prices_checked_at=instant).update(prices_succeeded_at=instant):
            overtaken = True
        if saved:
            return "saved"
        if overtaken:
            return "recent"
        return "current" if all(prices for _, prices in fetched) else "failed"
    except OperationalError as error:
        if "locked" not in str(error).lower():
            raise
        return "failed"


def _value_holding(quantity, price_row, scale, today):
    """Exact holding value via finance_rules.holding_value_minor; returns (minor, price_date, stale, overflow)."""
    if quantity == 0:
        return 0, None, False, False
    if price_row is None:
        return None, None, False, False
    try:
        minor = holding_value_minor(quantity, price_row.unit_price, scale)
    except ValueError:
        return None, price_row.effective_date, False, True
    return minor, price_row.effective_date, is_price_stale(price_row.effective_date, today), False


@dataclass(frozen=True)
class _Position:
    """One value of an account on one date with the rows it came from; minor None means unknown, never zero."""
    asset: Asset | None = None  # None for reporting-currency cash and for a missing balance
    observation: object = None  # BalanceObservation or HoldingObservation; None: no record by that date
    price: PriceObservation | None = None
    minor: int | None = None
    stale: bool = False
    overflow: bool = False


def _current(rows, day):
    """The row in effect on a date, from active rows ordered newest first."""
    return next((row for row in rows if row.effective_date <= day), None)


def _value_account(account, balances, holdings, prices, *, currency, scale, day):
    """The only valuation (BR-002, BR-005): what an account holds and is worth on one date, own balance first.

    Takes loaded active rows, newest first (prices by asset id), and ignores rows effective after the date.
    Other holdings of a pre-DEC-048 account follow as positions of unknown value. No currency: all unknown.
    """
    latest = {}
    for row in holdings:
        if row.effective_date <= day:
            latest.setdefault(row.asset_id, row)
    own = _Position()
    if currency is not None and account.unit == currency:
        balance = _current(balances, day)
        if balance is not None:
            own = _Position(observation=balance, minor=balance.cash_minor)
    elif currency is not None:
        held = next((row for row in latest.values() if _asset_matches_unit(row.asset, account.unit)), None)
        if held is not None:
            price = _current(prices.get(held.asset_id, ()), day) if held.quantity > 0 else None
            minor, _, stale, overflow = _value_holding(held.quantity, price, scale, day)
            own = _Position(held.asset, held, price, minor, stale, overflow)
    return [own] + [
        _Position(row.asset, row) for row in latest.values() if row is not own.observation and row.quantity != 0
    ]


def _total_parts(positions):
    """What one account adds to total_wealth: its known value, and one unknown for everything without a value."""
    own, *others = positions
    return ([] if own.minor is None else [own.minor]) + ([None] if own.minor is None or others else [])


def _by_key(rows, key):
    grouped = {}
    for row in rows:
        grouped.setdefault(getattr(row, key), []).append(row)
    return grouped


def rename_account(owner, *, account_id, expected_version, name):
    """Rename one owned active account atomically; matching-state version mismatch replays."""
    require_owner(owner)
    if type(account_id) is not int or type(expected_version) is not int or expected_version < 1:
        raise UpdateError("Güncelleme bilgileri geçersiz.")
    try:
        name = clean_account_name(name)
    except ValueError as error:
        raise UpdateError(str(error), "invalid") from None
    normalized_name = account_name_key(name)
    try:
        with transaction.atomic():
            account = Account.objects.filter(owner=owner, pk=account_id).select_for_update().first()
            if account is None:
                raise UpdateError("Hesap bulunamadı.", "not_found")
            if account.archived_at is not None:
                raise UpdateError("Arşivlenmiş hesap yeniden adlandırılamaz.", "archived")
            if account.version != expected_version:
                if account.name == name:
                    return account
                raise UpdateError(STALE_ACCOUNT_MESSAGE, "stale")
            if account.name == name:
                return account
            if Account.objects.filter(owner=owner, normalized_name=normalized_name).exclude(pk=account.pk).exists():
                raise UpdateError(DUPLICATE_ACCOUNT_NAME, "duplicate")
            account.name = name
            account.normalized_name = normalized_name
            account.version += 1
            account.save(update_fields=["name", "normalized_name", "version"])
            return account
    except IntegrityError:
        if Account.objects.filter(owner=owner, normalized_name=normalized_name).exclude(pk=account_id).exists():
            raise UpdateError(DUPLICATE_ACCOUNT_NAME, "duplicate") from None
        raise
    except OperationalError as error:
        _busy_or_raise(error)


def set_account_archived(owner, *, account_id, expected_version, archived, clock=utc_now):
    """Archive or unarchive one owned account atomically; matching-state version mismatch replays."""
    require_owner(owner)
    if type(account_id) is not int or type(expected_version) is not int or expected_version < 1 or type(archived) is not bool:
        raise UpdateError("Güncelleme bilgileri geçersiz.")
    resolve_due_occurrences(owner, clock=clock)
    try:
        with transaction.atomic():
            instant = _aware_utc(clock)
            account = Account.objects.filter(owner=owner, pk=account_id).select_for_update().first()
            if account is None:
                raise UpdateError("Hesap bulunamadı.", "not_found")
            is_archived = account.archived_at is not None
            if account.version != expected_version:
                if is_archived == archived:
                    return account
                raise UpdateError(STALE_ACCOUNT_MESSAGE, "stale")
            if is_archived == archived:
                return account
            account.archived_at = instant if archived else None
            account.version += 1
            account.save(update_fields=["archived_at", "version"])
            if not archived:
                preferences = UserSettings.objects.filter(owner=owner).first()
                today = owner_today(preferences, instant)
                for flow in RecurringFlow.objects.select_for_update().filter(
                    owner=owner, account=account, stopped_at__isnull=True,
                ).order_by("pk"):
                    flow.schedule_after = today
                    flow.version += 1
                    flow.save(update_fields=["schedule_after", "version"])
            return account
    except OperationalError as error:
        _busy_or_raise(error)


def account_history(owner, account_id, *, clock=utc_now):
    """Owner-scoped chronological history of all balance and holding observations for one account."""
    require_owner(owner)
    if type(account_id) is not int:
        raise UpdateError("Hesap bulunamadı.", "not_found")
    _resolve_for_read(owner, clock=clock)
    with transaction.atomic():
        account = Account.objects.filter(owner=owner, pk=account_id).first()
        if account is None:
            raise UpdateError("Hesap bulunamadı.", "not_found")
        preferences = UserSettings.objects.filter(owner=owner).first()
        currency = preferences.reporting_currency if preferences else ""
        zone = ZoneInfo(_owner_zone_name(preferences))
        balances = list(BalanceObservation.objects.filter(owner=owner, account=account))
        holdings = list(HoldingObservation.objects.filter(owner=owner, account=account).select_related("asset"))
        movements = list(SavingsMovement.objects.filter(owner=owner, account=account).select_related("counter_account"))
        occurrences = {
            occ.posting_batch_id: occ
            for occ in RecurringOccurrence.objects.filter(
                owner=owner, flow__account=account, posting_batch_id__isnull=False,
            )
        }
    superseded_balances = {row.supersedes_id: row for row in balances if row.supersedes_id is not None}
    superseded_holdings = {row.supersedes_id: row for row in holdings if row.supersedes_id is not None}
    movement_by_batch = {}
    for m in movements:
        existing = movement_by_batch.get(m.batch_id)
        if existing is None or (existing.withdrawn_at is not None and m.withdrawn_at is None):
            movement_by_batch[m.batch_id] = m
    def _is_flow_or_undo(obs):
        if obs.origin == "automatic":
            return True
        mov = movement_by_batch.get(obs.batch_id)
        if mov is not None and mov.kind in ("contribution", "withdrawal") and obs.reason in ("Para ekle", "Para çek"):
            return True
        return mov is None and obs.reason == UNDO_REASON
    scale = currency_scale(currency) if currency else PROTOTYPE_SCALE
    is_active_account = account.archived_at is None
    rows = []
    for row in balances:
        successor = superseded_balances.get(row.pk)
        superseded = successor is not None
        corrected = superseded and not _is_flow_or_undo(successor)
        m = movement_by_batch.get(row.batch_id)
        occ = occurrences.get(row.batch_id)
        is_opening = row.supersedes_id is None and row.recorded_at == account.created_at and m is None
        movement_data = None if m is None else {
            "kind": m.kind,
            "kind_label": MOVEMENT_KINDS[m.kind],
            "amount": format_minor(_amount_to_minor(m.amount, scale)),
            "counter_account": m.counter_account.name if m.counter_account_id else None,
            "withdrawn": m.withdrawn_at is not None,
        }
        flow_label = (
            FLOW_MOVEMENT_LABELS[m.kind] if m is not None
            else "Açılış" if is_opening
            else "Geri alındı" if row.reason == UNDO_REASON
            else "Nakit"
        )
        rows.append((
            (row.effective_date, row.recorded_at, 1, row.pk),
            {
                "kind_label": "Nakit",
                "flow_label": flow_label,
                "automatic": row.origin == "automatic",
                "flow_name": occ.name if occ is not None else None,
                "is_opening": is_opening,
                "value": format_minor(row.cash_minor),
                "currency": currency,
                "effective_date": row.effective_date,
                "recorded_at": row.recorded_at,
                "recorded_local": row.recorded_at.astimezone(zone).strftime("%Y-%m-%d %H:%M"),
                "reason": row.reason,
                "superseded": superseded,
                "status": "Düzeltildi" if corrected else ("" if superseded else "Etkin"),
                "movement": movement_data,
                "movement_id": m.pk if m is not None else None,
                "can_undo": bool(
                    is_active_account and m is not None and m.withdrawn_at is None
                    and m.kind in ("contribution", "withdrawal")
                ),
            },
        ))
    for row in holdings:
        successor = superseded_holdings.get(row.pk)
        superseded = successor is not None
        corrected = superseded and not _is_flow_or_undo(successor)
        m = movement_by_batch.get(row.batch_id)
        occ = occurrences.get(row.batch_id)
        is_opening = row.supersedes_id is None and row.recorded_at == account.created_at and m is None
        movement_data = None if m is None else {
            "kind": m.kind,
            "kind_label": MOVEMENT_KINDS[m.kind],
            "amount": f"{quantity_text(m.amount)} {row.asset.label}",
            "counter_account": m.counter_account.name if m.counter_account_id else None,
            "withdrawn": m.withdrawn_at is not None,
        }
        flow_label = (
            FLOW_MOVEMENT_LABELS[m.kind] if m is not None
            else "Açılış" if is_opening
            else "Geri alındı" if row.reason == UNDO_REASON
            else "Varlık"
        )
        rows.append((
            (row.effective_date, row.recorded_at, 0, row.pk),
            {
                "kind_label": "Varlık",
                "flow_label": flow_label,
                "automatic": row.origin == "automatic",
                "flow_name": occ.name if occ is not None else None,
                "is_opening": is_opening,
                "value": f"{quantity_text(row.quantity)} {row.asset.label}",
                "currency": None,
                "effective_date": row.effective_date,
                "recorded_at": row.recorded_at,
                "recorded_local": row.recorded_at.astimezone(zone).strftime("%Y-%m-%d %H:%M"),
                "reason": row.reason,
                "superseded": superseded,
                "status": "Düzeltildi" if corrected else ("" if superseded else "Etkin"),
                "movement": movement_data,
                "movement_id": m.pk if m is not None else None,
                "can_undo": bool(
                    is_active_account and m is not None and m.withdrawn_at is None
                    and m.kind in ("contribution", "withdrawal")
                ),
            },
        ))
    rows.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in rows]


def account_detail_summary(owner, account_id, *, clock=utc_now):
    """Owner-scoped header summary for one account using the owner's local date."""
    require_owner(owner)
    if type(account_id) is not int:
        raise UpdateError("Hesap bulunamadı.", "not_found")
    _resolve_for_read(owner, clock=clock)
    with transaction.atomic():
        account = Account.objects.filter(owner=owner, pk=account_id).first()
        if account is None:
            raise UpdateError("Hesap bulunamadı.", "not_found")
        preferences = UserSettings.objects.filter(owner=owner).first()
        today = owner_today(preferences, _aware_utc(clock))
        currency_ok = preferences is not None and (
            preferences.reporting_currency in SUPPORTED_CURRENCIES
            and preferences.minor_unit_scale == PROTOTYPE_SCALE
        )
        reporting_currency = preferences.reporting_currency if currency_ok else None
        is_reporting = currency_ok and account.unit == reporting_currency
        balance = None
        unit_balance = None
        minor = None
        value = None
        price_date = None
        stale = False
        price_overflow = False
        effective_date = None
        automatic_date = None
        newest_first = ("-effective_date", "-recorded_at", "-pk")
        if is_reporting:
            current = BalanceObservation.objects.filter(
                account=account, successor__isnull=True, effective_date__lte=today,
            ).order_by(*newest_first).first()
            review = BalanceObservation.objects.filter(
                account=account, effective_date__lte=today,
            ).exclude(origin="automatic").order_by(*newest_first).first()
            if current is not None:
                minor = current.cash_minor
                balance = format_minor(current.cash_minor)
                value = balance
                automatic_date = current.effective_date if current.origin == "automatic" else None
            if review is not None:
                effective_date = review.effective_date
        elif currency_ok:
            asset = Asset.objects.filter(owner=owner, **account_asset_spec(account.unit)).first()
            current = None if asset is None else HoldingObservation.objects.filter(
                account=account, asset=asset, successor__isnull=True, effective_date__lte=today,
            ).select_related("asset").order_by(*newest_first).first()
            review = None if asset is None else HoldingObservation.objects.filter(
                account=account, asset=asset, effective_date__lte=today,
            ).exclude(origin="automatic").order_by(*newest_first).first()
            if current is not None:
                unit_balance = f"{quantity_text(current.quantity)} {current.asset.label}"
                automatic_date = current.effective_date if current.origin == "automatic" else None
                price_row = (
                    PriceObservation.objects.filter(
                        owner=owner, asset=asset, successor__isnull=True, effective_date__lte=today,
                    ).order_by(*newest_first).first()
                    if current.quantity > 0
                    else None
                )
                minor, price_date, stale, price_overflow = _value_holding(
                    current.quantity, price_row, preferences.minor_unit_scale, today,
                )
                value = format_minor(minor) if minor is not None else None
            if review is not None:
                effective_date = review.effective_date
        return {
            "id": account.pk,
            "name": account.name,
            "unit": account.unit,
            "unit_label": ACCOUNT_UNITS[account.unit],
            "kind_label": ACCOUNT_KINDS[account.kind],
            "version": account.version,
            "is_archived": account.archived_at is not None,
            "is_reporting": is_reporting,
            "currency": reporting_currency if is_reporting else None,
            "reporting_currency": reporting_currency,
            "balance": balance,
            "unit_balance": unit_balance,
            "minor": minor,
            "value": value,
            "price_date": price_date,
            "stale": stale,
            "price_overflow": price_overflow,
            "value_known": balance is not None or unit_balance is not None,
            "effective_date": effective_date,
            "automatic_date": automatic_date,
        }


def _distribution(parts, currency, *, total_overflow):
    """Chart slices from (names and unit of a slice, its valued accounts).

    Without a usable total there are no shares, and a sum above the limit leaves no slices:
    the others alone would look like the whole.
    """
    sums = [sum(account["minor"] for account in members) for _, members in parts]
    if any(minor > MAX_MINOR for minor in sums):
        return []
    shares = None if total_overflow else distribution_shares(sums)
    return [
        {**facts, "minor": minor, "text": f"{currency} {format_minor(minor)}",
         "share": f"%{shares[number]}" if shares else None}
        for number, ((facts, _), minor) in enumerate(zip(parts, sums))
    ]


def recorded_accounts(owner, *, clock=utc_now):
    """The accounts, total and distributions of the owner's local today, after due flows are posted."""
    require_owner(owner)
    _resolve_for_read(owner, clock=clock)
    with transaction.atomic():
        preferences = UserSettings.objects.filter(owner=owner).first()
        return _account_overview(owner, preferences, owner_today(preferences, _aware_utc(clock)))


_NEWEST_FIRST = ("-effective_date", "-recorded_at", "-pk")


def _newest_rows(rows, *keys):
    """The newest row per key: all that the value of one date needs of a long history (NFR-007)."""
    return rows.annotate(
        position=Window(RowNumber(), partition_by=keys, order_by=_NEWEST_FIRST),
    ).filter(position=1).order_by(*_NEWEST_FIRST)


def _account_overview(owner, preferences, today):
    """One owner-scoped query set supplies cards, valuation, the exact wealth total and both distributions."""
    # Latest eligible active revision: effective <= owner's local today, then recorded order.
    recorded = {"owner": owner, "effective_date__lte": today}
    eligible = {**recorded, "successor__isnull": True}
    accounts = list(Account.objects.filter(owner=owner, archived_at__isnull=True).prefetch_related(
        Prefetch("observations", to_attr="opening_records",
                 queryset=_newest_rows(BalanceObservation.objects.filter(**eligible), "account_id")),
        Prefetch("observations", to_attr="review_balance_records",
                 queryset=_newest_rows(BalanceObservation.objects.filter(**recorded).exclude(origin="automatic"), "account_id")),
        Prefetch("holdings", to_attr="holding_records", queryset=_newest_rows(
            HoldingObservation.objects.filter(**eligible), "account_id", "asset_id",
        ).prefetch_related("asset")),
        Prefetch("holdings", to_attr="review_holding_records", queryset=_newest_rows(
            HoldingObservation.objects.filter(**recorded).exclude(origin="automatic"), "account_id", "asset_id",
        ).prefetch_related("asset")),
    ))
    price_rows = list(_newest_rows(PriceObservation.objects.filter(**eligible), "asset_id"))
    archived = [
        {
            "id": account.pk, "name": account.name,
            "kind_label": ACCOUNT_KINDS[account.kind],
            "unit_label": ACCOUNT_UNITS[account.unit],
            "version": account.version,
        }
        for account in Account.objects.filter(owner=owner, archived_at__isnull=False)
    ]
    prices = _by_key(price_rows, "asset_id")
    reporting_currency = _supported_currency(preferences)
    currency_ok = reporting_currency is not None
    scale = preferences.minor_unit_scale if currency_ok else None
    account_values = []
    unknown_cash = 0
    has_value_overflow = False
    has_valued_holdings = False
    cards = []
    unpriced_totals = {}
    stale_assets = {}
    with localcontext() as context:
        context.prec = 80
        for account in accounts:
            is_reporting = currency_ok and account.unit == reporting_currency
            positions = _value_account(
                account, account.opening_records, account.holding_records, prices,
                currency=reporting_currency, scale=scale, day=today,
            )
            own, *others = positions
            held = sorted((p.observation for p in positions if p.asset is not None and p.observation.quantity != 0),
                          key=lambda r: (r.asset.kind, r.asset.currency, r.asset.unit, r.asset.karat))
            val_minor = own.minor
            price_date = own.price.effective_date if own.price is not None else None
            if is_reporting:
                observation = own.observation
                known = observation is not None
                review_obs = account.review_balance_records[0] if account.review_balance_records else None
                unit_balance = None
                effective_date = review_obs.effective_date if review_obs is not None else None
                automatic_date = (
                    observation.effective_date
                    if observation is not None and observation.origin == "automatic"
                    else None
                )
                updated = review_obs is not None and review_obs.recorded_at != account.created_at
                if not known:
                    unknown_cash += 1
            else:
                known = False
                observation = None
                if not currency_ok:
                    unknown_cash += 1
                    unit_balance = None
                    effective_date = None
                    automatic_date = None
                    updated = False
                else:
                    primary = own.observation
                    review_primary = next(
                        (row for row in account.review_holding_records if _asset_matches_unit(row.asset, account.unit)),
                        None,
                    )
                    if primary is not None:
                        unit_balance = f"{quantity_text(primary.quantity)} {primary.asset.label}"
                        automatic_date = primary.effective_date if primary.origin == "automatic" else None
                        if primary.quantity > 0 and own.price is None:
                            key = (primary.asset.kind, primary.asset.currency, primary.asset.unit, primary.asset.karat)
                            asset, qty = unpriced_totals.get(key, (primary.asset, Decimal(0)))
                            unpriced_totals[key] = (asset, qty + primary.quantity)
                        elif own.overflow:
                            has_value_overflow = True
                        elif val_minor is not None and price_date is not None:
                            has_valued_holdings = True
                            if own.stale:
                                key = (primary.asset.kind, primary.asset.currency, primary.asset.unit, primary.asset.karat)
                                stale_assets.setdefault(key, (primary.asset, own.price))
                    else:
                        unit_balance = None
                        automatic_date = None
                    if review_primary is not None:
                        effective_date = review_primary.effective_date
                        updated = review_primary.recorded_at != account.created_at
                    else:
                        effective_date = None
                        updated = False
            for row in (position.observation for position in others):
                key = (row.asset.kind, row.asset.currency, row.asset.unit, row.asset.karat)
                asset, qty = unpriced_totals.get(key, (row.asset, Decimal(0)))
                unpriced_totals[key] = (asset, qty + row.quantity)
            val_text = format_minor(val_minor) if val_minor is not None else None
            card = {
                "id": account.pk, "name": account.name,
                "unit": account.unit, "unit_label": ACCOUNT_UNITS[account.unit],
                "is_reporting": is_reporting,
                "currency": reporting_currency if currency_ok else "Desteklenmeyen para birimi",
                "balance": format_minor(observation.cash_minor) if known else None,
                "unit_balance": unit_balance,
                "value": val_text,
                "minor": val_minor,
                "swatch": account.unit if val_minor is not None else None,  # colour key; None is unknown
                "parts": _total_parts(positions),
                "price_date": price_date,
                "stale": own.stale,
                "price_overflow": own.overflow,
                "effective_date": effective_date,
                "automatic_date": automatic_date,
                "kind_label": ACCOUNT_KINDS[account.kind],
                "updated": updated,
                "holdings": [f"{quantity_text(row.quantity)} {row.asset.label}" for row in held],
            }
            account_values += card["parts"]
            cards.append(card)
    total_overflow = False
    try:
        wealth = total_wealth(account_values)
    except ValueError:
        total_overflow = True
        total_balance = None
        unknown = sum(1 for v in account_values if v is None)
        total_complete = False
    else:
        total_balance = format_minor(wealth.known_minor)
        unknown = wealth.unknown_count
        total_complete = wealth.complete
    unpriced_holdings = [
        f"{quantity_text(qty)} {asset.label}"
        for _, (asset, qty) in sorted(unpriced_totals.items())
    ]
    stale_prices = [
        {
            "asset_id": asset.pk,
            "label": _price_unit_label(asset),
            "asset_label": asset.label,
            "effective_date": price_row.effective_date,
        }
        for _, (asset, price_row) in sorted(stale_assets.items())
    ]
    known = [card for card in cards if card["minor"] is not None]
    by_type = [({"name": label, "unit": unit}, [card for card in known if card["unit"] == unit])
               for unit, label in ACCOUNT_UNITS.items()]
    slices = _distribution([part for part in by_type if part[1]], reporting_currency, total_overflow=total_overflow)
    account_slices = _distribution(
        [({"name": card["name"], "unit": card["unit"], "id": card["id"]}, [card]) for card in known],
        reporting_currency, total_overflow=total_overflow,
    )
    # Display strings come from the server; the browser only uses the integers for arc size (BR-011).
    summary = "; ".join(f"{item['name']} {item['text']}" for item in slices) or (
        "Toplam desteklenen sınırı aşıyor" if total_overflow else "Bilinen bakiye yok"
    )
    if unknown:
        summary += f"; {unknown} hesap için değer bilinmiyor (dış kesikli yay, pay değil)"
    return {
        "accounts": cards, "account_count": len(cards), "total_balance": total_balance,
        "total_complete": total_complete, "total_overflow": total_overflow,
        "has_value_overflow": has_value_overflow, "has_valued_holdings": has_valued_holdings,
        "cash_complete": not unknown_cash,
        "unpriced_holdings": unpriced_holdings, "stale_prices": stale_prices,
        "currency": reporting_currency,
        "chart": {"slices": slices, "unknown": unknown}, "chart_summary": f"Varlık türüne göre dağılım: {summary}",
        "account_slices": account_slices,
        "archived": archived,
        "today": today,
    }


CALCULATION_VERSION = 1  # raise it when a change of the valuation rules makes saved points incomparable
HISTORY_WAIT_DAYS = 7
HISTORY_PAGE_SIZE = 50
CHART_POINT_LIMIT = 400


@dataclass(frozen=True)
class _HistoryRows:
    """Everything the points of one owner are valued from; read once, then used for every date."""
    # shortcut: every visit reads all active rows of the owner, narrow it when one owner has tens of thousands of them
    preferences: UserSettings
    currency: str
    today: date
    accounts: list  # (account, local creation date, local archive date or None)
    balances: dict  # active rows by account id, newest first; prices by asset id
    holdings: dict
    prices: dict
    points: dict  # newest WealthSnapshot by date


def _load_history(owner, preferences, today, *, only=None):
    """All dates up to today, or with only the rows that value this one date."""
    zone = _owner_zone_name(preferences)
    active = {"owner": owner, "successor__isnull": True}

    def chains(rows, *keys):
        rows = rows.filter(**active, effective_date__lte=only or today)
        return _by_key(_newest_rows(rows, *keys) if only else rows.order_by(*_NEWEST_FIRST), keys[0])

    return _HistoryRows(
        preferences=preferences, currency=_supported_currency(preferences), today=today,
        accounts=[
            (row, local_date(row.created_at, zone), row.archived_at and local_date(row.archived_at, zone))
            for row in Account.objects.filter(owner=owner).order_by("pk")
        ],
        balances=chains(BalanceObservation.objects, "account_id"),
        holdings=chains(HoldingObservation.objects.prefetch_related("asset"), "account_id", "asset_id"),
        prices=chains(PriceObservation.objects, "asset_id"),
        points={row.as_of_date: row for row in WealthSnapshot.objects.filter(**active)},
    )


def _value_date(rows, day):
    """(account, positions) of every account that counts on a date: opened by then and not archived by its end."""
    return [
        (account, _value_account(
            account, rows.balances.get(account.pk, ()), rows.holdings.get(account.pk, ()), rows.prices,
            currency=rows.currency, scale=rows.preferences.minor_unit_scale, day=day,
        ))
        for account, opened, archived in rows.accounts
        if opened <= day and (archived is None or archived > day)
    ]


def _pending_dates(rows):
    """Dates after the first point and before today without a point: days with a recorded balance and month ends."""
    if not rows.points:
        return []
    first = min(rows.points)
    days = {row.effective_date for group in (rows.balances, rows.holdings) for chain in group.values() for row in chain}
    year, month = first.year, first.month
    while (year, month) < (rows.today.year, rows.today.month):  # this month's end is not before today
        days.add(date(year, month, monthrange(year, month)[1]))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return sorted(day for day in days if first < day < rows.today and day not in rows.points)


def _lacks_price(position, day):
    return (position.asset is not None and position.observation.quantity > 0
            and (position.price is None or is_price_stale(position.price.effective_date, day)))


def _must_wait(rows, day, positions):
    """A past point is saved once and for all, so a missing or old price first gets the chance to arrive.

    It waits for seven days and, with the provider on, for a good round that could have asked for the date:
    one after that date and after every balance used on it was recorded.
    """
    lacking = [position for position in positions if _lacks_price(position, day)]
    if not lacking:
        return False
    age = (rows.today - day).days
    if age <= HISTORY_WAIT_DAYS:
        return True
    if (not settings.PRICE_PROVIDER or age > PRICE_REQUEST_DAYS
            or not any(_provider_base(position.asset) for position in lacking)):
        return False
    good_round = rows.preferences.prices_succeeded_at
    return (good_round is None or good_round != rows.preferences.prices_checked_at
            or local_date(good_round, _owner_zone_name(rows.preferences)) <= day
            or good_round <= max(p.observation.recorded_at for p in positions if p.observation is not None))


def _snapshot_line(owner, account, position):
    observation, price = position.observation, position.price
    is_cash = observation is not None and position.asset is None
    with localcontext() as context:
        context.prec = 80
        quantity = Decimal(observation.cash_minor).scaleb(-PROTOTYPE_SCALE) if is_cash else (
            observation.quantity if observation is not None else None)
    return SnapshotLine(
        owner=owner, account=account, account_name=account.name, unit=account.unit, asset=position.asset,
        quantity=quantity,
        unit_price=price.unit_price if price is not None else None,
        price_date=price.effective_date if price is not None else None,
        value_minor=position.minor,
        observation_date=observation.effective_date if observation is not None else None,
        balance_observation=observation if is_cash else None,
        holding_observation=None if is_cash else observation,
        price_observation=price,
        stale=position.stale,
        issue="" if position.minor is not None else "missing_balance" if observation is None
        else "overflow" if position.overflow else "missing_price",
    )


def _new_snapshot(owner, rows, day, valued, *, instant):
    """An unsaved point with its unsaved lines."""
    lines = [_snapshot_line(owner, account, position) for account, positions in valued for position in positions]
    values = [value for _, positions in valued for value in _total_parts(positions)]
    try:
        subtotal = total_wealth(values).known_minor
    except ValueError:
        subtotal = None
    return WealthSnapshot(
        owner=owner, as_of_date=day, generated_at=instant, currency=rows.currency,
        minor_unit_scale=rows.preferences.minor_unit_scale, calculation_version=CALCULATION_VERSION,
        subtotal_minor=subtotal, unknown_count=values.count(None), stale_count=sum(line.stale for line in lines),
        source_digest=_fingerprint([CALCULATION_VERSION, rows.currency, sorted(
            [line.account_id, line.asset_id or 0, line.balance_observation_id, line.holding_observation_id,
             line.price_observation_id, line.issue, line.stale] for line in lines
        )]),
    ), lines


def _lost_race(error, model=WealthSnapshot):
    """Another request saved the point (or report) first or the database is busy; any other database error is a fault.

    A second snapshot line for one account is a fault too: hiding it would end the history in silence.
    """
    table = model._meta.db_table
    state = getattr(error.__cause__, "sqlstate", None)
    if state == "23505":  # unique violation
        return error.__cause__.diag.table_name == table
    return state in ("40001", "40P01", "55P03") or any(  # serialization, deadlock, lock not available
        text in str(error).lower() for text in (f"unique constraint failed: {table}.", "locked"))


@contextmanager
def coherent_read():
    """Must run outside a transaction: on PostgreSQL its own one reads a single committed state (REPEATABLE READ),
    so a write between two of its queries cannot mix versions. SQLite gives that to every transaction.
    """
    with transaction.atomic(durable=True):
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        yield


def capture_snapshots(owner, *, clock=utc_now):
    """FR-015 / FR-044: save the points that are due; a lost race or a busy database leaves them to the next read.

    Must run outside a transaction, see coherent_read.
    """
    require_owner(owner)
    instant = _aware_utc(clock)
    try:
        with coherent_read():
            preferences = UserSettings.objects.filter(owner=owner).first()
            if _supported_currency(preferences) is None:
                return
            rows = _load_history(owner, preferences, owner_today(preferences, instant))
            due = []
            for day in [*_pending_dates(rows), rows.today]:
                valued = _value_date(rows, day)
                if not valued or (day != rows.today and _must_wait(
                        rows, day, [position for _, positions in valued for position in positions])):
                    continue
                snapshot, lines = _new_snapshot(owner, rows, day, valued, instant=instant)
                current = rows.points.get(day)  # only today can have a point already
                if current is not None and current.source_digest == snapshot.source_digest:
                    continue
                snapshot.supersedes = current
                due.append((snapshot, lines))
            if due:
                WealthSnapshot.objects.bulk_create([snapshot for snapshot, _ in due])
                for snapshot, lines in due:
                    for line in lines:
                        line.snapshot = snapshot
                SnapshotLine.objects.bulk_create([line for _, lines in due for line in lines])
    except (IntegrityError, OperationalError) as error:
        if not _lost_race(error):
            raise


# Tells a known zero from a day without any known value, which is stored as 0 too.
_HAS_VALUE = Exists(SnapshotLine.objects.filter(snapshot=OuterRef("pk"), value_minor__isnull=False))


def _newest_points(owner):
    """Newest revision per date, newest date first."""
    return WealthSnapshot.objects.filter(owner=owner, successor__isnull=True).annotate(
        has_value=_HAS_VALUE,
    ).order_by("-as_of_date")


def _known_subtotal(point):
    """Subtotal in minor units; None above the limit or when no value at all was known (never shown as zero)."""
    return point.subtotal_minor if point.has_value else None


def _signed_minor(value):
    return f"{'+' if value > 0 else '-' if value < 0 else ''}{format_minor(abs(value))}"


def _point_notes(point):
    return ([f"Eksik: {point.unknown_count}"] if point.unknown_count else []) + (["Eski fiyat"] if point.stale_count else [])


def wealth_chart(owner):
    """Newest points for the line chart, oldest first. Text is ready to show; the integers only place the marks."""
    require_owner(owner)
    points = []
    for point in list(_newest_points(owner)[:CHART_POINT_LIMIT])[::-1]:
        minor = _known_subtotal(point)
        points.append({
            "day": (point.as_of_date - date(1970, 1, 1)).days,
            "date": point.as_of_date.isoformat(),
            "minor": minor,
            "text": "Bilinmiyor" if minor is None else f"{point.currency} {format_minor(minor)}",
            "note": " · ".join(_point_notes(point)),
            "incomplete": point.unknown_count > 0,
        })
    drawn = [point for point in points if point["minor"] is not None]
    if len(drawn) < 2:
        return {"points": points, "drawable": False}
    return {
        "points": points, "drawable": True, "has_incomplete": any(point["incomplete"] for point in drawn),
        "summary": "; ".join(f"{point['date']}: {point['text']}{' (eksik)' if point['incomplete'] else ''}"
                             for point in (drawn[0], drawn[-1])),
    }


def snapshot_history(owner, *, page=1):
    """Owner-scoped points for the table, newest first, and the dates of the last two."""
    require_owner(owner)
    paginator = Paginator(_newest_points(owner), HISTORY_PAGE_SIZE)
    page_obj = paginator.get_page(page)
    points = list(page_obj.object_list)
    preferences = UserSettings.objects.filter(owner=owner).first()
    zone = ZoneInfo(_owner_zone_name(preferences))
    revisions = dict(
        WealthSnapshot.objects.filter(owner=owner, as_of_date__in=[point.as_of_date for point in points])
        .values("as_of_date").annotate(total=Count("pk")).values_list("as_of_date", "total")
    )
    rows = []
    for point in points:
        generated = point.generated_at.astimezone(zone)
        minor = _known_subtotal(point)
        rows.append({
            "date": point.as_of_date,
            "currency": point.currency,
            "subtotal": format_minor(minor) if minor is not None else None,
            "over_limit": point.subtotal_minor is None,
            "unknown_count": point.unknown_count,
            "stale": point.stale_count > 0,
            "generated_local": generated.strftime("%Y-%m-%d %H:%M") if generated.date() != point.as_of_date else None,
            "updates": revisions[point.as_of_date] - 1,
        })
    last_two = list(_newest_points(owner).values_list("as_of_date", flat=True)[:2])
    return {
        "rows": rows, "last_two": last_two[::-1] if len(last_two) == 2 else None,
        "page": page_obj.number, "num_pages": paginator.num_pages,
        "previous_page": page_obj.previous_page_number() if page_obj.has_previous() else None,
        "next_page": page_obj.next_page_number() if page_obj.has_next() else None,
    }


UNKNOWN_REASONS = {
    "unconfirmed": "Bu aralıktaki tüm para giriş ve çıkışlarının kayıtlı olduğu onaylanmadı.",
    "accounts": "Hesaplar iki tarih arasında değişti: hesap açılmış, arşivlenmiş veya arşivden çıkarılmış.",
    "missing": "İki noktadan en az birinde değer eksik.",
    "stale": "İki noktadan en az birinde 7 günden eski fiyat kullanıldı.",
    "unpriced": "Başka birimdeki bir giriş veya çıkışın o tarihte kullanılabilir fiyatı yok.",
    "version": "İki nokta farklı para birimi veya hesaplama sürümüyle kaydedildi.",
    "unreflected": "Bir giriş veya çıkış, tarihinin noktası kaydedildikten sonra eklendi; nokta bu tutarı içermiyor.",
    "withdrawn": "Geri alınan veya düzeltilen bir giriş, çıkış ya da transfer iki noktadan yalnızca birinin tutarında yer alıyor.",
    "transfer": "Hesaplar arası bir transferin iki tarafı bu aralıkta eşleşmiyor: karşı hesabın kaydı yok, tutarı farklı veya tarihi aralığın dışında.",
    "limit": "Kalan fark desteklenen sınırı aşıyor.",
}


def _interval_points(owner, start, end):
    if type(start) is not date or type(end) is not date:
        raise UpdateError("Geçerli tarihler girin.")
    if start >= end:
        raise UpdateError("Başlangıç tarihi bitiş tarihinden önce olmalı.")
    points = {point.as_of_date: point for point in _newest_points(owner).filter(as_of_date__in=(start, end))}
    for day in (start, end):
        if day not in points:
            raise UpdateError(f"{day.isoformat()} için kayıtlı nokta yok. Tablodaki tarihlerden birini seçin.", "not_found")
    return points[start], points[end]


def _interval_digest(owner, points, lines, movements):
    """What a confirmation was given for: both points, the movements with their prices, corrected source rows."""
    corrected = [
        sorted(model.objects.filter(
            owner=owner, supersedes_id__in={getattr(line, field) for line in lines} - {None},
        ).values_list("supersedes_id", flat=True))
        for model, field in ((BalanceObservation, "balance_observation_id"), (HoldingObservation, "holding_observation_id"),
                             (PriceObservation, "price_observation_id"))
    ]
    return _fingerprint([
        [point.pk for point in points],
        [[row.pk, row.kind, quantity_text(row.amount), row.effective_date.isoformat(), row.withdrawn_at is not None,
          price.pk if price is not None else None] for row, price in movements],
        corrected,
    ])


def _has_unreflected_flow(points):
    """A counted movement whose balance would belong to a point's date but was written after that point was saved.

    Batch ids of one account only grow, because every write holds the account lock.
    """
    source_batch = Coalesce(OuterRef("balance_observation__batch_id"), OuterRef("holding_observation__batch_id"))
    return SnapshotLine.objects.filter(snapshot__in=points).filter(Exists(SavingsMovement.objects.filter(
        account_id=OuterRef("account_id"), withdrawn_at__isnull=True, batch_id__gt=source_batch,
        effective_date__gte=OuterRef("observation_date"), effective_date__lte=OuterRef("snapshot__as_of_date"),
    ))).exists()


def _rows_holding(movement, rows):
    """Ids of the balance rows whose amount includes a withdrawn movement; rows are its account's own, oldest first.

    A flow row builds on the row in effect before it. A balance the owner entered stands on its own, unless
    Geri al later took the amount out of it. The row that took the movement back never includes it.
    """
    undo_batch = next((row.batch_id for row in rows if row.batch_id > movement.batch_id
                       and row.recorded_at == movement.withdrawn_at and row.reason == UNDO_REASON
                       and row.origin == "derived"), None)  # an owner may type the same reason
    including, in_effect = set(), {}  # in_effect: newest row so far by date
    for row in rows:
        base = in_effect.get(max(in_effect, default=None))  # a flow is refused when a later record exists
        if row.batch_id == movement.batch_id:
            includes = True
        elif row.batch_id == undo_batch:
            includes = False
        elif row.origin != "owner":
            includes = base is not None and base.pk in including
        elif row.supersedes_id is not None and row.effective_date == movement.effective_date:
            # A new total withdraws the movement it replaces; an addition (HoldingChange "add") keeps it.
            includes = row.supersedes_id in including and row.recorded_at < movement.withdrawn_at
        else:
            includes = (undo_batch is not None and movement.batch_id < row.batch_id < undo_batch
                        and row.effective_date >= movement.effective_date)
        if includes:
            including.add(row.pk)
        in_effect[row.effective_date] = row
    return including


def _has_half_withdrawn_movement(owner, points, lines):
    """A movement taken back or corrected later whose money is in exactly one of the two points (BR-018).

    Its own date can lie outside the interval: the money leaves the balance on the day of the correction.
    """
    withdrawn = list(SavingsMovement.objects.filter(
        owner=owner, withdrawn_at__isnull=False, account__in={line.account_id for line in lines},
        effective_date__lte=points[1].as_of_date,
    ))
    if not withdrawn:
        return False
    accounts = {movement.account_id for movement in withdrawn}
    for model, field in ((BalanceObservation, "balance_observation_id"), (HoldingObservation, "holding_observation_id")):
        rows = _by_key(model.objects.filter(owner=owner, account__in=accounts).order_by("pk"), "account_id")
        used = [{getattr(line, field) for line in lines if line.snapshot_id == point.pk} for point in points]
        for movement in withdrawn:
            including = _rows_holding(movement, rows.get(movement.account_id, ()))
            if including.isdisjoint(used[0]) != including.isdisjoint(used[1]):
                return True
    return False


def _has_unpaired_transfer(movements):
    """One leg of an internal transfer moves a balance without its counterpart, so the total changes by itself."""
    legs = {kind: Counter() for kind in INTERNAL_MOVEMENT_KINDS}
    for row, _ in movements:
        if row.withdrawn_at is None and row.kind in legs:
            pair = (row.account_id, row.counter_account_id)
            legs[row.kind][(pair if row.kind == "internal_out" else pair[::-1], row.amount)] += 1
    return legs["internal_out"] != legs["internal_in"]


def compare_snapshots(owner, *, start, end, clock=utc_now):
    """FR-039 / BR-018: change between two points, net contributions and the residual, or every reason it is unknown."""
    require_owner(owner)
    _resolve_for_read(owner, clock=clock)
    first, last = points = _interval_points(owner, start, end)
    lines = list(SnapshotLine.objects.filter(owner=owner, snapshot__in=points))
    # One loaded set of movements and prices gives both the net and the digest, so they cannot disagree.
    movements = _interval_movements(owner, start, end)
    net = _net_of(movements, last.currency)
    digest = _interval_digest(owner, points, lines, movements)
    confirmed = MovementConfirmation.objects.filter(
        owner=owner, start_snapshot=first, end_snapshot=last, source_digest=digest,
    ).exists()
    covered, covered_last = ({line.account_id for line in lines if line.snapshot_id == point.pk} for point in points)
    moved = {
        account_id for row, _ in movements if row.withdrawn_at is None
        for account_id in (row.account_id, row.counter_account_id) if account_id is not None
    }
    start_minor, end_minor = _known_subtotal(first), _known_subtotal(last)
    applies = {
        "unconfirmed": not confirmed,
        # Money of an account outside both points, opened and archived in between, would otherwise look like a residual.
        "accounts": covered != covered_last or not moved <= covered,
        "missing": any(point.unknown_count or point.subtotal_minor is None for point in points),
        "stale": any(point.stale_count for point in points),
        "unpriced": net is None,
        "version": (first.currency, first.minor_unit_scale, first.calculation_version)
        != (last.currency, last.minor_unit_scale, last.calculation_version),
        "unreflected": _has_unreflected_flow(points),
        "withdrawn": _has_half_withdrawn_movement(owner, points, lines),
        "transfer": _has_unpaired_transfer(movements),
    }
    attribution = Attribution(AttributionStatus.UNKNOWN, None)
    if start_minor is not None and end_minor is not None and net is not None:
        try:
            attribution = attribute_change(
                start_minor, end_minor, net, interval_complete=confirmed,
                comparable_coverage=not any(value for name, value in applies.items() if name != "unconfirmed"),
            )
        except ValueError:
            applies["limit"] = True
    known_change = start_minor is not None and end_minor is not None and first.currency == last.currency
    change = end_minor - start_minor if known_change else None
    residual = attribution.residual_minor
    return {
        "start": start, "end": end, "points": points, "currency": last.currency, "confirmed": confirmed, "digest": digest,
        "change_minor": change, "net_minor": net, "attribution": attribution,
        "reasons": [UNKNOWN_REASONS[name] for name, value in applies.items() if value],
        "change": None if change is None else _signed_minor(change),
        "net": None if net is None else _signed_minor(net),
        "residual": None if residual is None else _signed_minor(residual),
    }


def confirm_interval(owner, *, start, end, expected_digest, clock=utc_now):
    """BR-018: save the owner's statement that all money flows of the interval are recorded, for exactly what was shown."""
    require_owner(owner)
    try:
        shown = compare_snapshots(owner, start=start, end=end, clock=clock)
        if shown["digest"] != expected_digest:
            raise UpdateError("Kayıtlar bu sayfa açıldıktan sonra değişti. Güncel tutarları kontrol edip yeniden onaylayın.", "stale")
        first, last = shown["points"]
        return MovementConfirmation.objects.get_or_create(
            owner=owner, start_snapshot=first, end_snapshot=last, source_digest=expected_digest,
            defaults={"confirmed_at": _aware_utc(clock)},
        )[0]
    except OperationalError as error:
        _busy_or_raise(error)
