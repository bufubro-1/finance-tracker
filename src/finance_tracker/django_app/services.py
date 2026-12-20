"""Owner-scoped synthetic openings, updates, movement annotations and reads; no external integration writes."""

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal, localcontext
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
from finance_tracker.finance_rules import (
    attribute_change, currency_scale, net_external_contributions, parse_money_minor,
)

from .models import (
    ACCOUNT_KINDS, ASSET_CURRENCIES, COIN_KARATS, GOLD_UNITS,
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
            raise CreationError(DUPLICATE_ACCOUNT_NAME, "name") from None
        raise
    except OperationalError as error:
        if "locked" not in str(error).lower():
            raise
        raise CreationError("Yerel veritabanı meşgul. Formu tekrar gönderin; açılış bakiyesi yalnızca bir kez kaydedilir.") from None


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
    amount: object  # str, Decimal or int major units; parsed exactly, never float; must be > 0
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
        # TASK-044/041 extend movement validation to each account's own unit.
        try:
            movement_minor = parse_money_minor(m.amount, currency)
        except ValueError:
            raise UpdateError("Geçerli, pozitif bir değişiklik tutarı girin.") from None
        if movement_minor < 1:
            raise UpdateError("Değişiklik tutarı sıfırdan büyük olmalıdır.")
        with localcontext() as context:
            context.prec = 80
            movement_amount = Decimal(movement_minor).scaleb(-currency_scale(currency))
        if minor is None:
            raise UpdateError("Değişikliğin kaynağı yalnızca nakit bakiyesi girildiğinde kaydedilebilir.")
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
            today = instant.date()
            preferences = UserSettings.objects.filter(owner=owner).first()
            if preferences is None:
                raise UpdateError("Güncellenecek hesap bulunamadı.", "not_found")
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
            if any(a.currency == preferences.reporting_currency for a in assets.values()):
                raise UpdateError("Raporlama para birimindeki tutarı nakit bakiyesi olarak girin.")
            for c, *_, movement in cleaned:
                if accounts[c.account_id].archived_at is not None:
                    raise UpdateError("Arşivlenmiş hesap güncellenemez.", "archived")
                if movement and movement[2] is not None and counter_accounts[movement[2]].archived_at is not None:
                    raise UpdateError("Arşivlenmiş hesap karşı hesap olarak seçilemez.", "archived")
                if c.effective_date > today:
                    raise UpdateError("Geçerlilik tarihi gelecekte olamaz.")
                if accounts[c.account_id].version != c.expected_version:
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
                    if movement is not None:
                        m_kind, m_amount, counter_id = movement
                        movements.append(SavingsMovement.objects.create(
                            owner=owner, account=account, batch=batch, kind=m_kind,
                            amount=m_amount, effective_date=c.effective_date,
                            counter_account_id=counter_id, recorded_at=instant,
                        ))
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
    ).values_list("kind", "amount"))
    if not rows:
        return 0
    preferences = UserSettings.objects.filter(owner=owner).first()
    if preferences is None:
        raise ValueError("Reporting currency settings are missing.")
    scale = currency_scale(preferences.reporting_currency)
    return net_external_contributions(
        (MOVEMENT_RULE_KINDS[kind], _amount_to_minor(amount, scale)) for kind, amount in rows
    )


def change_attribution(owner, *, start_minor, end_minor, start, end):
    """Period change attribution; stays UNKNOWN until TASK-010 adds interval confirmation."""
    net_minor = net_contributions(owner, start=start, end=end)
    return attribute_change(
        start_minor, end_minor, net_minor,
        interval_complete=False, comparable_coverage=False,
    )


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
        balances = list(BalanceObservation.objects.filter(owner=owner, account=account))
        holdings = list(HoldingObservation.objects.filter(owner=owner, account=account).select_related("asset"))
        movements = list(SavingsMovement.objects.filter(owner=owner, account=account).select_related("counter_account"))
    superseded_balances = {row.supersedes_id for row in balances if row.supersedes_id is not None}
    superseded_holdings = {row.supersedes_id for row in holdings if row.supersedes_id is not None}
    movement_by_batch = {}
    for m in movements:
        existing = movement_by_batch.get(m.batch_id)
        if existing is None or (existing.withdrawn_at is not None and m.withdrawn_at is None):
            movement_by_batch[m.batch_id] = m
    scale = currency_scale(currency) if currency else 2
    rows = []
    for row in balances:
        superseded = row.pk in superseded_balances
        m = movement_by_batch.get(row.batch_id)
        movement_data = None if m is None else {
            "kind": m.kind,
            "kind_label": MOVEMENT_KINDS[m.kind],
            "amount": format_minor(_amount_to_minor(m.amount, scale)),
            "counter_account": m.counter_account.name if m.counter_account_id else None,
            "withdrawn": m.withdrawn_at is not None,
        }
        rows.append((
            (row.effective_date, row.recorded_at, 1, row.pk),
            {
                "kind_label": "Nakit",
                "value": format_minor(row.cash_minor),
                "currency": currency,
                "effective_date": row.effective_date,
                "recorded_at": row.recorded_at,
                "reason": row.reason,
                "superseded": superseded,
                "status": "Düzeltildi" if superseded else "Etkin",
                "movement": movement_data,
            },
        ))
    for row in holdings:
        superseded = row.pk in superseded_holdings
        rows.append((
            (row.effective_date, row.recorded_at, 0, row.pk),
            {
                "kind_label": "Varlık",
                "value": f"{quantity_text(row.quantity)} {row.asset.label}",
                "currency": None,
                "effective_date": row.effective_date,
                "recorded_at": row.recorded_at,
                "reason": row.reason,
                "superseded": superseded,
                "status": "Düzeltildi" if superseded else "Etkin",
            },
        ))
    rows.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in rows]


def recorded_accounts(owner, *, clock=utc_now):
    """One owner-scoped query set supplies both cards and the exact subtotal."""
    require_owner(owner)
    with transaction.atomic():
        preferences = UserSettings.objects.filter(owner=owner).first()
        # Latest eligible active revision: effective <= today (UTC date; no user timezone yet), then recorded order.
        today = _aware_utc(clock).date()
        eligible = {"effective_date__lte": today, "successor__isnull": True}
        newest_first = ("-effective_date", "-recorded_at", "-pk")
        accounts = list(Account.objects.filter(owner=owner, archived_at__isnull=True).prefetch_related(
            Prefetch("observations", to_attr="opening_records",
                     queryset=BalanceObservation.objects.filter(**eligible).order_by(*newest_first)),
            Prefetch("holdings", to_attr="holding_records",
                     queryset=HoldingObservation.objects.filter(**eligible).select_related("asset").order_by(*newest_first)),
        ))
        archived = [
            {"id": account.pk, "name": account.name, "kind_label": ACCOUNT_KINDS[account.kind], "version": account.version}
            for account in Account.objects.filter(owner=owner, archived_at__isnull=False)
        ]
    currency_ok = preferences is not None and (
        preferences.reporting_currency, preferences.minor_unit_scale
    ) == ("USD", 2)
    total = 0
    unknown = 0
    unknown_cash = 0
    cards = []
    slices = []
    holding_totals = {}
    with localcontext() as context:
        context.prec = 80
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
            else:
                unknown_cash += 1
            unknown += bool(held) or not known
            for row in held:
                key = (row.asset.kind, row.asset.currency, row.asset.unit, row.asset.karat)
                asset, qty = holding_totals.get(key, (row.asset, Decimal(0)))
                holding_totals[key] = (asset, qty + row.quantity)
            card = {
                "id": account.pk, "name": account.name,
                "currency": "USD" if currency_ok else "Desteklenmeyen para birimi",
                "balance": format_minor(observation.cash_minor) if known else None,
                "minor": observation.cash_minor if known else None,
                "effective_date": observation.effective_date if known else None,
                "swatch": None,
                "kind_label": ACCOUNT_KINDS[account.kind],
                "updated": known and observation.recorded_at != account.created_at,
                "holdings": [f"{quantity_text(row.quantity)} {row.asset.label}" for row in held],
                "holding_map": {
                    (f"currency:{row.asset.currency}" if row.asset.kind == "currency"
                     else f"gold:{row.asset.unit}" + (f":{row.asset.karat}" if row.asset.karat else "")):
                    f"{quantity_text(row.quantity)} {row.asset.label}"
                    for row in held
                },
            }
            if known:
                # Swatches cycle through six chart colours; the table and tooltip tell accounts apart.
                card["swatch"] = len(slices) % 6 + 1
                slices.append({"name": account.name, "minor": card["minor"], "text": f"USD {card['balance']}"})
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
        "unpriced_holdings": unpriced_holdings, "currency": "USD" if currency_ok else None,
        "chart": {"slices": slices, "unknown": unknown}, "chart_summary": f"Hesaba göre dağılım: {summary}",
        "archived": archived,
    }
