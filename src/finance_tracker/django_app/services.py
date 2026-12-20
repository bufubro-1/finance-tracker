"""Owner-scoped synthetic openings, updates, movement annotations, onboarding and reads; no external integration writes."""

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, localcontext
import hashlib
import json
import unicodedata
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Prefetch

from .account_rules import (
    ACCOUNT_UNITS, DEFAULT_REPORTING_CURRENCY, DEFAULT_TIMEZONE, MAX_MINOR, PROTOTYPE_SCALE,
    SUPPORTED_CURRENCIES, account_name_key, clean_account_name, format_minor,
    parse_opening_balance, parse_quantity, quantity_text, validate_currency,
    validate_unit,
)
from finance_tracker.finance_rules import (
    attribute_change, currency_scale, local_date, net_external_contributions, parse_money_minor,
)

from .models import (
    ACCOUNT_KINDS, ASSET_CURRENCIES,
    INTERNAL_MOVEMENT_KINDS, MOVEMENT_KINDS, MOVEMENT_RULE_KINDS,
    Account, Asset, BalanceObservation, HoldingObservation, SavingsMovement,
    UpdateBatch, UserSettings,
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
                    effective_date=owner_today(preferences, instant), recorded_at=instant,
                )
            else:
                asset = Asset.objects.get_or_create(owner=owner, **account_asset_spec(unit))[0]
                HoldingObservation.objects.create(
                    owner=owner, account=account, asset=asset, batch=batch, quantity=quantity,
                    effective_date=owner_today(preferences, instant), recorded_at=instant,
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
    """code: invalid | not_found | stale | archived | duplicate | key_conflict | reason_required | busy."""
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
                       "recorded_at": instant, "reason": reason}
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


def _current_flow_observation(owner, account, preferences, today):
    currency_ok = preferences is not None and (
        preferences.reporting_currency in SUPPORTED_CURRENCIES
        and preferences.minor_unit_scale == PROTOTYPE_SCALE
    )
    if not currency_ok:
        raise UpdateError("Hesabın güncel bakiyesi bilinmiyor; işlem kaydedilemez.")
    if (BalanceObservation.objects.filter(account=account, successor__isnull=True, effective_date__gt=today).exists()
            or HoldingObservation.objects.filter(account=account, successor__isnull=True, effective_date__gt=today).exists()):
        raise UpdateError("Bu hesapta bugünden sonraki bir tarihe ait kayıt var; işlem kaydedilemez.")
    is_reporting = account.unit == preferences.reporting_currency
    if is_reporting:
        current = BalanceObservation.objects.filter(
            account=account, successor__isnull=True, effective_date__lte=today,
        ).order_by("-effective_date", "-recorded_at", "-pk").first()
        if current is None:
            raise UpdateError("Hesabın güncel bakiyesi bilinmiyor; işlem kaydedilemez.")
        return True, None, current
    asset = Asset.objects.filter(owner=owner, **account_asset_spec(account.unit)).first()
    current = None if asset is None else HoldingObservation.objects.filter(
        account=account, asset=asset, successor__isnull=True, effective_date__lte=today,
    ).order_by("-effective_date", "-recorded_at", "-pk").first()
    if current is None:
        raise UpdateError("Hesabın güncel bakiyesi bilinmiyor; işlem kaydedilemez.")
    return False, asset, current


def record_money_flow(owner, *, account_id, expected_version, direction, amount, submission_key, clock=utc_now):
    """BR-025 / DEC-048: add or withdraw in the account's unit, atomically with its movement."""
    require_owner(owner)
    if (type(account_id) is not int or type(expected_version) is not int
            or expected_version < 1 or direction not in MONEY_FLOW_DIRECTIONS):
        raise UpdateError("Güncelleme bilgileri geçersiz.")
    key = UUID(str(submission_key))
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
            is_reporting, asset, current = _current_flow_observation(owner, account, preferences, today)
            if is_reporting:
                new_minor = current.cash_minor + amount_minor if direction == "add" else current.cash_minor - amount_minor
                if new_minor < 0:
                    raise UpdateError(EXCESS_WITHDRAWAL_MESSAGE)
                if new_minor > MAX_MINOR:
                    raise UpdateError("Yeni bakiye desteklenen sınırı aşıyor.")
            else:
                with localcontext() as context:
                    context.prec = 80
                    new_quantity = (
                        current.quantity + amount_decimal
                        if direction == "add"
                        else current.quantity - amount_decimal
                    )
                if new_quantity < 0:
                    raise UpdateError(EXCESS_WITHDRAWAL_MESSAGE)
                try:
                    new_quantity = parse_quantity(new_quantity)
                    if account.unit != "gold" and _amount_to_minor(new_quantity, PROTOTYPE_SCALE) > MAX_MINOR:
                        raise ValueError("overflow")
                except ValueError:
                    raise UpdateError("Yeni bakiye desteklenen sınırı aşıyor.") from None
            batch = UpdateBatch.objects.create(
                owner=owner, submission_key=key, fingerprint=fingerprint, recorded_at=instant,
            )
            tip = current if current.effective_date == today else None
            reason = ("Para ekle" if direction == "add" else "Para çek") if tip is not None else ""
            if is_reporting:
                observation = BalanceObservation.objects.create(
                    owner=owner, account=account, batch=batch, cash_minor=new_minor,
                    effective_date=today, recorded_at=instant, supersedes=tip, reason=reason,
                )
            else:
                observation = HoldingObservation.objects.create(
                    owner=owner, account=account, asset=asset, batch=batch, quantity=new_quantity,
                    effective_date=today, recorded_at=instant, supersedes=tip, reason=reason,
                )
            movement = SavingsMovement.objects.create(
                owner=owner, account=account, batch=batch,
                kind="contribution" if direction == "add" else "withdrawal",
                amount=amount_decimal, effective_date=today, recorded_at=instant,
            )
            account.version += 1
            account.save(update_fields=["version"])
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
            tip = current if current.effective_date == today else None
            if is_reporting:
                observation = BalanceObservation.objects.create(
                    owner=owner, account=account, batch=batch, cash_minor=new_minor,
                    effective_date=today, recorded_at=instant, supersedes=tip, reason="Geri al",
                )
            else:
                observation = HoldingObservation.objects.create(
                    owner=owner, account=account, asset=asset, batch=batch, quantity=new_quantity,
                    effective_date=today, recorded_at=instant, supersedes=tip, reason="Geri al",
                )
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


def net_contributions(owner, *, start, end):
    """Net external contributions (contributions - withdrawals) with start < effective_date <= end."""
    require_owner(owner)
    if type(start) is not date or type(end) is not date:
        raise ValueError("A plain date is required.")
    rows = list(SavingsMovement.objects.filter(
        owner=owner, withdrawn_at__isnull=True,
        effective_date__gt=start, effective_date__lte=end,
    ).values_list("kind", "amount", "account__unit"))
    if not rows:
        return 0
    preferences = UserSettings.objects.filter(owner=owner).first()
    if preferences is None:
        raise ValueError("Reporting currency settings are missing.")
    if any(unit != preferences.reporting_currency for _, _, unit in rows):
        return None
    scale = currency_scale(preferences.reporting_currency)
    return net_external_contributions(
        (MOVEMENT_RULE_KINDS[kind], _amount_to_minor(amount, scale)) for kind, amount, _ in rows
    )


def change_attribution(owner, *, start_minor, end_minor, start, end):
    """Period change attribution; stays UNKNOWN until TASK-010 adds interval confirmation."""
    net_minor = net_contributions(owner, start=start, end=end)
    return attribute_change(
        start_minor, end_minor, 0 if net_minor is None else net_minor,
        interval_complete=False, comparable_coverage=False,
    )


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
            return account
    except OperationalError as error:
        _busy_or_raise(error)


def account_history(owner, account_id):
    """Owner-scoped chronological history of all balance and holding observations for one account."""
    require_owner(owner)
    if type(account_id) is not int:
        raise UpdateError("Hesap bulunamadı.", "not_found")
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
    superseded_balances = {row.supersedes_id: row for row in balances if row.supersedes_id is not None}
    superseded_holdings = {row.supersedes_id: row for row in holdings if row.supersedes_id is not None}
    movement_by_batch = {}
    for m in movements:
        existing = movement_by_batch.get(m.batch_id)
        if existing is None or (existing.withdrawn_at is not None and m.withdrawn_at is None):
            movement_by_batch[m.batch_id] = m
    def _is_flow_or_undo(obs):
        mov = movement_by_batch.get(obs.batch_id)
        if mov is not None and mov.kind in ("contribution", "withdrawal") and obs.reason in ("Para ekle", "Para çek"):
            return True
        return mov is None and obs.reason == "Geri al"
    scale = currency_scale(currency) if currency else PROTOTYPE_SCALE
    is_active_account = account.archived_at is None
    rows = []
    for row in balances:
        successor = superseded_balances.get(row.pk)
        superseded = successor is not None
        corrected = superseded and not _is_flow_or_undo(successor)
        m = movement_by_batch.get(row.batch_id)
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
            else "Geri alındı" if row.reason == "Geri al"
            else "Nakit"
        )
        rows.append((
            (row.effective_date, row.recorded_at, 1, row.pk),
            {
                "kind_label": "Nakit",
                "flow_label": flow_label,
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
            else "Geri alındı" if row.reason == "Geri al"
            else "Varlık"
        )
        rows.append((
            (row.effective_date, row.recorded_at, 0, row.pk),
            {
                "kind_label": "Varlık",
                "flow_label": flow_label,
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
        effective_date = None
        if is_reporting:
            current = BalanceObservation.objects.filter(
                account=account, successor__isnull=True, effective_date__lte=today,
            ).order_by("-effective_date", "-recorded_at", "-pk").first()
            if current is not None:
                balance = format_minor(current.cash_minor)
                effective_date = current.effective_date
        elif currency_ok:
            asset = Asset.objects.filter(owner=owner, **account_asset_spec(account.unit)).first()
            current = None if asset is None else HoldingObservation.objects.filter(
                account=account, asset=asset, successor__isnull=True, effective_date__lte=today,
            ).select_related("asset").order_by("-effective_date", "-recorded_at", "-pk").first()
            if current is not None:
                unit_balance = f"{quantity_text(current.quantity)} {current.asset.label}"
                effective_date = current.effective_date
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
            "balance": balance,
            "unit_balance": unit_balance,
            "value_known": balance is not None or unit_balance is not None,
            "effective_date": effective_date,
        }


def recorded_accounts(owner, *, clock=utc_now):
    """One owner-scoped query set supplies both cards and the exact subtotal."""
    require_owner(owner)
    with transaction.atomic():
        preferences = UserSettings.objects.filter(owner=owner).first()
        # Latest eligible active revision: effective <= owner's local today, then recorded order.
        today = owner_today(preferences, _aware_utc(clock))
        eligible = {"effective_date__lte": today, "successor__isnull": True}
        newest_first = ("-effective_date", "-recorded_at", "-pk")
        accounts = list(Account.objects.filter(owner=owner, archived_at__isnull=True).prefetch_related(
            Prefetch("observations", to_attr="opening_records",
                     queryset=BalanceObservation.objects.filter(**eligible).order_by(*newest_first)),
            Prefetch("holdings", to_attr="holding_records",
                     queryset=HoldingObservation.objects.filter(**eligible).select_related("asset").order_by(*newest_first)),
        ))
        archived = [
            {
                "id": account.pk, "name": account.name,
                "kind_label": ACCOUNT_KINDS[account.kind],
                "unit_label": ACCOUNT_UNITS[account.unit],
                "version": account.version,
            }
            for account in Account.objects.filter(owner=owner, archived_at__isnull=False)
        ]
    currency_ok = preferences is not None and (
        preferences.reporting_currency in SUPPORTED_CURRENCIES
        and preferences.minor_unit_scale == PROTOTYPE_SCALE
    )
    reporting_currency = preferences.reporting_currency if currency_ok else None
    total = 0
    unknown = 0
    unknown_cash = 0
    cards = []
    slices = []
    holding_totals = {}
    with localcontext() as context:
        context.prec = 80
        for account in accounts:
            is_reporting = currency_ok and account.unit == reporting_currency
            latest = {}
            for row in account.holding_records:
                latest.setdefault(row.asset_id, row)
            # BR-002: an open position has no price yet, so the account's value is unknown, never zero.
            held = sorted((row for row in latest.values() if row.quantity != 0),
                          key=lambda r: (r.asset.kind, r.asset.currency, r.asset.unit, r.asset.karat))
            if is_reporting:
                known = bool(account.opening_records)
                observation = account.opening_records[0] if known else None
                unit_balance = None
                effective_date = observation.effective_date if known else None
                updated = known and observation.recorded_at != account.created_at
                if known:
                    total += observation.cash_minor
                else:
                    unknown_cash += 1
                unknown += bool(held) or not known
            else:
                known = False
                observation = None
                if not currency_ok:
                    unknown_cash += 1
                    unknown += 1
                    unit_balance = None
                    effective_date = None
                    updated = False
                else:
                    primary = next(
                        (row for row in latest.values() if _asset_matches_unit(row.asset, account.unit)),
                        None,
                    )
                    if primary is not None:
                        unit_balance = f"{quantity_text(primary.quantity)} {primary.asset.label}"
                        effective_date = primary.effective_date
                        updated = primary.recorded_at != account.created_at
                    else:
                        unit_balance = None
                        effective_date = None
                        updated = False
                    unknown += bool(held) or primary is None
            for row in held:
                key = (row.asset.kind, row.asset.currency, row.asset.unit, row.asset.karat)
                asset, qty = holding_totals.get(key, (row.asset, Decimal(0)))
                holding_totals[key] = (asset, qty + row.quantity)
            card = {
                "id": account.pk, "name": account.name,
                "unit": account.unit, "unit_label": ACCOUNT_UNITS[account.unit],
                "is_reporting": is_reporting,
                "currency": reporting_currency if currency_ok else "Desteklenmeyen para birimi",
                "balance": format_minor(observation.cash_minor) if known else None,
                "unit_balance": unit_balance,
                "minor": observation.cash_minor if known else None,
                "effective_date": effective_date,
                "swatch": None,
                "kind_label": ACCOUNT_KINDS[account.kind],
                "updated": updated,
                "holdings": [f"{quantity_text(row.quantity)} {row.asset.label}" for row in held],
            }
            if known:
                # Swatches cycle through six chart colours; the table and tooltip tell accounts apart.
                card["swatch"] = len(slices) % 6 + 1
                slices.append({"name": account.name, "minor": card["minor"], "text": f"{reporting_currency} {card['balance']}"})
            cards.append(card)
    unpriced_holdings = [
        f"{quantity_text(qty)} {asset.label}"
        for _, (asset, qty) in sorted(holding_totals.items())
    ]
    # Display strings come from the server; the browser only uses the integers for arc size (BR-011).
    summary = "; ".join(f"{item['name']} {item['text']}" for item in slices) or "Bilinen bakiye yok"
    if unknown:
        summary += f"; {unknown} hesap için değer bilinmiyor (dış kesikli yay, pay değil)"
    return {
        "accounts": cards, "account_count": len(cards), "total_balance": format_minor(total),
        "total_complete": not unknown, "cash_complete": not unknown_cash,
        "unpriced_holdings": unpriced_holdings, "currency": reporting_currency,
        "chart": {"slices": slices, "unknown": unknown}, "chart_summary": f"Hesaba göre dağılım: {summary}",
        "archived": archived,
    }
