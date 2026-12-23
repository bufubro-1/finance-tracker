"""Owner-scoped ORM subset: accounts, assets, update batches and revisable observations.

Same-owner integrity beyond the simple owner FKs is enforced on PostgreSQL by composite
foreign keys and triggers added in migrations 0002 and 0003 (SQLite keeps the checks
below plus the services). All records are disposable and synthetic until M-007.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from finance_tracker.finance_rules import CURRENCY_SCALES, MovementKind

from .account_rules import ACCOUNT_UNITS, DEFAULT_TIMEZONE, MAX_MINOR, SUPPORTED_CURRENCIES
from .fields import ExactDecimalField

ACCOUNT_KINDS = {"savings": "Birikim", "investment": "Yatırım"}
ASSET_CURRENCIES = SUPPORTED_CURRENCIES
PRICE_SOURCES = {"manual": "Elle", "api": "API"}
GOLD_UNITS = {"gram": "Gram altın", "ceyrek": "çeyrek altın", "yarim": "yarım altın", "tam": "tam altın"}
COIN_KARATS = (14, 18, 22, 24)  # DEC-044; gram gold has no karat (0)
MOVEMENT_KINDS = {
    "contribution": "Katkı",
    "withdrawal": "Çekim",
    "internal_in": "Transfer (gelen)",
    "internal_out": "Transfer (giden)",
}
INTERNAL_MOVEMENT_KINDS = ("internal_in", "internal_out")
MOVEMENT_RULE_KINDS = {
    "contribution": MovementKind.CONTRIBUTION,
    "withdrawal": MovementKind.WITHDRAWAL,
    "internal_in": MovementKind.INTERNAL,
    "internal_out": MovementKind.INTERNAL,
}
OBSERVATION_ORIGINS = [
    ("owner", "owner"),
    ("derived", "derived"),
    ("automatic", "automatic"),
]
RECURRING_DIRECTIONS = ("add", "withdraw")
RECURRING_OCCURRENCE_STATUSES = ("posted", "failed", "undone")
NOTIFICATION_KINDS = ("recurring_posted", "recurring_failed")
SNAPSHOT_ISSUES = ("", "missing_balance", "missing_price", "overflow")


class UserSettings(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reporting_currency = models.CharField(max_length=3)
    minor_unit_scale = models.PositiveSmallIntegerField()
    timezone = models.CharField(max_length=64, default=DEFAULT_TIMEZONE, db_default=DEFAULT_TIMEZONE)
    # Last price round, and last one in which every call succeeded (FR-055); equal after a good round.
    prices_checked_at = models.DateTimeField(null=True, editable=False)
    prices_succeeded_at = models.DateTimeField(null=True, editable=False)

    class Meta:
        constraints = [models.CheckConstraint(
            condition=models.Q(*(models.Q(reporting_currency=code, minor_unit_scale=scale)
                                 for code, scale in CURRENCY_SCALES.items()), _connector=models.Q.OR),
            name="usersettings_known_currency_scale",
        )]


class UpdateBatch(models.Model):
    """One user submission: replay key, immutable canonical fingerprint and write instant."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    submission_key = models.UUIDField(editable=False)
    fingerprint = models.CharField(max_length=64, editable=False)
    recorded_at = models.DateTimeField(editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "submission_key"], name="batch_owner_submission_key"),
            models.UniqueConstraint(fields=["id", "owner"], name="batch_id_owner"),  # composite-FK target
        ]


class Account(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    name = models.CharField(max_length=100)
    normalized_name = models.CharField(max_length=300)
    kind = models.CharField(max_length=10, default="savings", editable=False)  # ACCOUNT_KINDS
    unit = models.CharField(max_length=4, editable=False)  # ACCOUNT_UNITS
    version = models.PositiveIntegerField(default=1, editable=False)  # bumped by every committed write
    created_at = models.DateTimeField(editable=False)
    archived_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "normalized_name"], name="prototype_owner_account_name"),
            models.UniqueConstraint(fields=["id", "owner"], name="account_id_owner"),  # composite-FK target
            models.CheckConstraint(condition=models.Q(kind__in=list(ACCOUNT_KINDS)), name="account_known_kind"),
            models.CheckConstraint(condition=models.Q(unit__in=list(ACCOUNT_UNITS)), name="account_known_unit"),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="account_version_positive"),
        ]
        ordering = ["name", "pk"]


class BalanceObservation(models.Model):
    """Append-only. A correction is a new row that supersedes the current chain tip."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="observations")
    batch = models.ForeignKey(UpdateBatch, on_delete=models.PROTECT, related_name="observations")
    cash_minor = models.BigIntegerField(validators=[MinValueValidator(0), MaxValueValidator(MAX_MINOR)])
    effective_date = models.DateField()
    recorded_at = models.DateTimeField(editable=False)
    # One-to-one: a row has at most one successor; the active revision is the chain tip.
    supersedes = models.OneToOneField(
        "self", null=True, editable=False, on_delete=models.PROTECT, related_name="successor",
    )
    reason = models.CharField(max_length=200, blank=True)
    origin = models.CharField(
        max_length=9, choices=OBSERVATION_ORIGINS, default="owner", db_default="owner", editable=False,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cash_minor__gte=0, cash_minor__lte=MAX_MINOR),
                name="prototype_cash_minor_range",
            ),
            # One chain (root) per account and date; supersedes uniqueness gives one tip.
            models.UniqueConstraint(
                fields=["account", "effective_date"], condition=models.Q(supersedes__isnull=True),
                name="observation_one_root_per_date",
            ),
            models.UniqueConstraint(
                fields=["id", "owner", "account", "effective_date"], name="observation_chain_key",
            ),  # composite-FK target: successor keeps owner, account and date
            models.CheckConstraint(
                condition=models.Q(supersedes__isnull=True) | ~models.Q(reason=""),
                name="observation_correction_reason",
            ),
            # A revision always points at an older row, so chains cannot loop (ids only grow).
            models.CheckConstraint(
                condition=models.Q(supersedes__isnull=True) | models.Q(supersedes__lt=models.F("id")),
                name="observation_supersedes_older",
            ),
            models.CheckConstraint(
                condition=models.Q(origin__in=["owner", "derived", "automatic"]),
                name="observation_known_origin",
            ),
        ]


class Asset(models.Model):
    """What a holding counts. "" and 0 are the "none" values so the unique key has no NULL holes."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=8, editable=False)  # currency | gold
    currency = models.CharField(max_length=3, blank=True, editable=False)
    unit = models.CharField(max_length=6, blank=True, editable=False)
    karat = models.PositiveSmallIntegerField(default=0, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "kind", "currency", "unit", "karat"], name="asset_owner_identity",
            ),
            models.UniqueConstraint(fields=["id", "owner"], name="asset_id_owner"),  # composite-FK target
            models.CheckConstraint(
                condition=models.Q(kind="currency", currency__in=ASSET_CURRENCIES, unit="", karat=0)
                | models.Q(kind="gold", currency="", unit="gram", karat=0)
                | models.Q(kind="gold", currency="", unit__in=["ceyrek", "yarim", "tam"], karat__in=COIN_KARATS),
                name="asset_known_combination",
            ),
        ]

    @property
    def label(self):
        if self.kind == "currency":
            return self.currency
        return GOLD_UNITS[self.unit] + (f" ({self.karat} ayar)" if self.karat else "")


class HoldingObservation(models.Model):
    """Append-only, like BalanceObservation: one chain per account, asset and date."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="holdings")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="observations")
    batch = models.ForeignKey(UpdateBatch, on_delete=models.PROTECT, related_name="holdings")
    quantity = ExactDecimalField(max_digits=38, decimal_places=8)  # 0 closes the position
    effective_date = models.DateField()
    recorded_at = models.DateTimeField(editable=False)
    supersedes = models.OneToOneField(
        "self", null=True, editable=False, on_delete=models.PROTECT, related_name="successor",
    )
    reason = models.CharField(max_length=200, blank=True)
    origin = models.CharField(
        max_length=9, choices=OBSERVATION_ORIGINS, default="owner", db_default="owner", editable=False,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(quantity__gte=0), name="holding_quantity_nonnegative"),
            models.UniqueConstraint(
                fields=["account", "asset", "effective_date"], condition=models.Q(supersedes__isnull=True),
                name="holding_one_root_per_date",
            ),
            models.UniqueConstraint(
                fields=["id", "owner", "account", "asset", "effective_date"], name="holding_chain_key",
            ),  # composite-FK target
            models.CheckConstraint(
                condition=models.Q(supersedes__isnull=True) | ~models.Q(reason=""),
                name="holding_correction_reason",
            ),
            models.CheckConstraint(
                condition=models.Q(supersedes__isnull=True) | models.Q(supersedes__lt=models.F("id")),
                name="holding_supersedes_older",
            ),
            models.CheckConstraint(
                condition=models.Q(origin__in=["owner", "derived", "automatic"]),
                name="holding_known_origin",
            ),
        ]


class PriceObservation(models.Model):
    """Append-only dated unit price, manual or fetched, in owner's reporting currency (FR-005, FR-055)."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="prices")
    batch = models.ForeignKey(UpdateBatch, on_delete=models.PROTECT, related_name="prices")
    unit_price = ExactDecimalField(max_digits=38, decimal_places=8)
    effective_date = models.DateField()
    recorded_at = models.DateTimeField(editable=False)
    supersedes = models.OneToOneField(
        "self", null=True, editable=False, on_delete=models.PROTECT, related_name="successor",
    )
    reason = models.CharField(max_length=200, blank=True)
    source = models.CharField(max_length=6, default="manual", db_default="manual", editable=False)  # PRICE_SOURCES

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(unit_price__gt=0), name="price_unit_price_positive"),
            models.CheckConstraint(condition=models.Q(source__in=list(PRICE_SOURCES)), name="price_known_source"),
            models.UniqueConstraint(
                fields=["asset", "effective_date"], condition=models.Q(supersedes__isnull=True),
                name="price_one_root_per_date",
            ),
            models.UniqueConstraint(
                fields=["id", "owner", "asset", "effective_date"], name="price_chain_key",
            ),  # composite-FK target: successor keeps owner, asset and date
            models.CheckConstraint(
                condition=models.Q(supersedes__isnull=True) | ~models.Q(reason=""),
                name="price_correction_reason",
            ),
            models.CheckConstraint(
                condition=models.Q(supersedes__isnull=True) | models.Q(supersedes__lt=models.F("id")),
                name="price_supersedes_older",
            ),
        ]


class SavingsMovement(models.Model):
    """Append-only except withdrawn_at. Explains a cash balance change; never adds to a balance."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="movements")
    batch = models.ForeignKey(UpdateBatch, on_delete=models.PROTECT, related_name="movements")
    kind = models.CharField(max_length=12)  # MOVEMENT_KINDS
    amount = ExactDecimalField(max_digits=38, decimal_places=8)
    effective_date = models.DateField()
    counter_account = models.ForeignKey(
        Account, null=True, blank=True, on_delete=models.PROTECT, related_name="counter_movements",
    )
    withdrawn_at = models.DateTimeField(null=True, blank=True, editable=False)
    recorded_at = models.DateTimeField(editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="movement_amount_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=list(MOVEMENT_KINDS)),
                name="movement_known_kind",
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(kind__in=INTERNAL_MOVEMENT_KINDS) & models.Q(counter_account__isnull=False))
                    | (~models.Q(kind__in=INTERNAL_MOVEMENT_KINDS) & models.Q(counter_account__isnull=True))
                ),
                name="movement_internal_counter_account",
            ),
            models.CheckConstraint(
                condition=models.Q(counter_account__isnull=True) | ~models.Q(counter_account=models.F("account")),
                name="movement_distinct_counter_account",
            ),
        ]

    @property
    def rule_kind(self):
        return MOVEMENT_RULE_KINDS[self.kind]


class RecurringFlow(models.Model):
    """Owner-scoped standing weekly or monthly flow definition; holds no balance (BR-026)."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="recurring_flows")
    name = models.CharField(max_length=100)
    direction = models.CharField(max_length=8)  # add | withdraw
    amount = ExactDecimalField(max_digits=38, decimal_places=8)
    weekday = models.PositiveSmallIntegerField(null=True, blank=True)  # ISO 1..7
    month_day = models.PositiveSmallIntegerField(null=True, blank=True)  # 1..28
    start_date = models.DateField()
    schedule_after = models.DateField()
    stopped_at = models.DateTimeField(null=True, blank=True, editable=False)
    version = models.PositiveIntegerField(default=1, editable=False)
    created_at = models.DateTimeField(editable=False)
    submission_key = models.UUIDField(editable=False)
    fingerprint = models.CharField(max_length=64, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "submission_key"], name="recurring_flow_owner_submission_key",
            ),
            models.UniqueConstraint(
                fields=["id", "owner"], name="recurring_flow_id_owner",
            ),  # composite-FK target
            models.CheckConstraint(
                condition=models.Q(direction__in=list(RECURRING_DIRECTIONS)),
                name="recurring_flow_known_direction",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="recurring_flow_amount_positive",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(weekday__isnull=False, weekday__gte=1, weekday__lte=7, month_day__isnull=True)
                    | models.Q(weekday__isnull=True, month_day__isnull=False, month_day__gte=1, month_day__lte=28)
                ),
                name="recurring_flow_valid_schedule",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1),
                name="recurring_flow_version_positive",
            ),
        ]


class RecurringOccurrence(models.Model):
    """Append-only resolution record for one due date of a recurring flow, except one posted->undone change."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    flow = models.ForeignKey(RecurringFlow, on_delete=models.PROTECT, related_name="occurrences")
    due_date = models.DateField()
    status = models.CharField(max_length=8)  # posted | failed | undone
    failure_code = models.CharField(max_length=32, blank=True, default="")
    resolved_at = models.DateTimeField(editable=False)
    name = models.CharField(max_length=100, editable=False)
    direction = models.CharField(max_length=8, editable=False)
    amount = ExactDecimalField(max_digits=38, decimal_places=8, editable=False)
    posting_batch = models.OneToOneField(
        UpdateBatch, null=True, blank=True, editable=False,
        on_delete=models.PROTECT, related_name="recurring_posting",
    )
    undo_batch = models.OneToOneField(
        UpdateBatch, null=True, blank=True, editable=False,
        on_delete=models.PROTECT, related_name="recurring_undo",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["flow", "due_date"], name="recurring_occurrence_flow_due_date",
            ),
            models.UniqueConstraint(
                fields=["id", "owner"], name="recurring_occurrence_id_owner",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=list(RECURRING_OCCURRENCE_STATUSES)),
                name="recurring_occurrence_known_status",
            ),
            models.CheckConstraint(
                condition=models.Q(direction__in=list(RECURRING_DIRECTIONS)),
                name="recurring_occurrence_known_direction",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="recurring_occurrence_amount_positive",
            ),
            models.CheckConstraint(
                condition=(
                    (models.Q(status="failed", posting_batch__isnull=True, undo_batch__isnull=True)
                     & ~models.Q(failure_code=""))
                    | models.Q(status="posted", posting_batch__isnull=False, undo_batch__isnull=True, failure_code="")
                    | (models.Q(status="undone", posting_batch__isnull=False, undo_batch__isnull=False, failure_code="")
                       & ~models.Q(posting_batch=models.F("undo_batch")))
                ),
                name="recurring_occurrence_status_consistency",
            ),
        ]


class Notification(models.Model):
    """Owner-scoped in-app notification for one recurring occurrence; append-only except read_at once."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=24, editable=False)  # recurring_posted | recurring_failed
    occurrence = models.OneToOneField(
        RecurringOccurrence, on_delete=models.PROTECT, related_name="notification", editable=False,
    )
    created_at = models.DateTimeField(editable=False)
    read_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__in=list(NOTIFICATION_KINDS)),
                name="notification_known_kind",
            ),
        ]
        indexes = [
            models.Index(
                fields=["owner", "id"],
                condition=models.Q(read_at__isnull=True),
                name="notification_owner_unread_idx",
            ),
            models.Index(
                fields=["owner", "-id"],
                name="notification_owner_newest_idx",
            ),
        ]


class WealthSnapshot(models.Model):
    """Append-only wealth of one owner on one date; only a point of the current date gets a newer revision (BR-019)."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    as_of_date = models.DateField()
    generated_at = models.DateTimeField(editable=False)
    currency = models.CharField(max_length=3, editable=False)
    minor_unit_scale = models.PositiveSmallIntegerField(editable=False)
    calculation_version = models.PositiveSmallIntegerField(editable=False)
    subtotal_minor = models.BigIntegerField(null=True, editable=False)  # known values; null: above the supported limit
    unknown_count = models.PositiveIntegerField(editable=False)
    stale_count = models.PositiveIntegerField(editable=False)
    source_digest = models.CharField(max_length=64, editable=False)
    supersedes = models.OneToOneField(
        "self", null=True, editable=False, on_delete=models.PROTECT, related_name="successor",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "as_of_date"], condition=models.Q(supersedes__isnull=True),
                name="snapshot_one_root_per_date",
            ),
            models.UniqueConstraint(fields=["id", "owner"], name="snapshot_id_owner"),  # composite-FK target
            models.UniqueConstraint(
                fields=["id", "owner", "as_of_date"], name="snapshot_chain_key",
            ),  # composite-FK target: successor keeps owner and date
            models.CheckConstraint(
                condition=models.Q(supersedes__isnull=True) | models.Q(supersedes__lt=models.F("id")),
                name="snapshot_supersedes_older",
            ),
            models.CheckConstraint(
                condition=models.Q(subtotal_minor__isnull=True)
                | models.Q(subtotal_minor__gte=0, subtotal_minor__lte=MAX_MINOR),
                name="snapshot_subtotal_range",
            ),
        ]


class SnapshotLine(models.Model):
    """Append-only frozen value and sources of one account (and asset) inside a snapshot."""
    snapshot = models.ForeignKey(WealthSnapshot, on_delete=models.PROTECT, related_name="lines")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    account_name = models.CharField(max_length=100, editable=False)
    unit = models.CharField(max_length=4, editable=False)  # ACCOUNT_UNITS
    asset = models.ForeignKey(Asset, null=True, on_delete=models.PROTECT, related_name="+")  # null: cash or no record
    quantity = ExactDecimalField(max_digits=38, decimal_places=8, null=True, editable=False)
    unit_price = ExactDecimalField(max_digits=38, decimal_places=8, null=True, editable=False)
    price_date = models.DateField(null=True, editable=False)
    value_minor = models.BigIntegerField(null=True, editable=False)
    observation_date = models.DateField(null=True, editable=False)
    balance_observation = models.ForeignKey(
        BalanceObservation, null=True, editable=False, on_delete=models.PROTECT, related_name="+",
    )
    holding_observation = models.ForeignKey(
        HoldingObservation, null=True, editable=False, on_delete=models.PROTECT, related_name="+",
    )
    price_observation = models.ForeignKey(
        PriceObservation, null=True, editable=False, on_delete=models.PROTECT, related_name="+",
    )
    stale = models.BooleanField(default=False, editable=False)
    issue = models.CharField(max_length=15, blank=True, editable=False)  # SNAPSHOT_ISSUES

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["snapshot", "account"], condition=models.Q(asset__isnull=True),
                name="snapshotline_one_cash_line",
            ),
            models.UniqueConstraint(fields=["snapshot", "account", "asset"], name="snapshotline_one_asset_line"),
            models.CheckConstraint(condition=models.Q(issue__in=SNAPSHOT_ISSUES), name="snapshotline_known_issue"),
            models.CheckConstraint(
                condition=models.Q(issue="", value_minor__gte=0, value_minor__lte=MAX_MINOR, value_minor__isnull=False)
                | (~models.Q(issue="") & models.Q(value_minor__isnull=True)),
                name="snapshotline_value_or_issue",
            ),
            # A composite foreign key with a NULL column checks nothing, so a source always comes with its date.
            models.CheckConstraint(
                condition=models.Q(
                    issue="missing_balance", quantity__isnull=True, observation_date__isnull=True, asset__isnull=True,
                    balance_observation__isnull=True, holding_observation__isnull=True, price_observation__isnull=True,
                )
                | (~models.Q(issue="missing_balance") & models.Q(quantity__isnull=False, observation_date__isnull=False) & (
                    models.Q(balance_observation__isnull=False, holding_observation__isnull=True, asset__isnull=True,
                             price_observation__isnull=True)
                    | models.Q(balance_observation__isnull=True, holding_observation__isnull=False, asset__isnull=False)
                )),
                name="snapshotline_one_source",
            ),
            models.CheckConstraint(
                condition=models.Q(price_observation__isnull=True, unit_price__isnull=True, price_date__isnull=True)
                | models.Q(price_observation__isnull=False, unit_price__isnull=False, price_date__isnull=False),
                name="snapshotline_price_with_date",
            ),
        ]


class MonthlyReport(models.Model):
    """Append-only report of one owner and calendar month; the page is drawn from this row alone (FR-043, BR-019)."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    period_start = models.DateField(editable=False)
    period_end = models.DateField(editable=False)
    generated_at = models.DateTimeField(editable=False)
    currency = models.CharField(max_length=3, editable=False)
    minor_unit_scale = models.PositiveSmallIntegerField(editable=False)
    calculation_version = models.PositiveSmallIntegerField(editable=False)
    # The saved point of period_end, if there was one; the report's own value is in the payload.
    wealth_snapshot = models.ForeignKey(
        WealthSnapshot, null=True, editable=False, on_delete=models.PROTECT, related_name="+",
    )
    supersedes = models.OneToOneField(
        "self", null=True, editable=False, on_delete=models.PROTECT, related_name="successor",
    )
    payload = models.JSONField(editable=False)  # text, integers, booleans and null only, see reports.py

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "period_start"], condition=models.Q(supersedes__isnull=True),
                name="report_one_root_per_period",
            ),
            models.UniqueConstraint(
                fields=["id", "owner", "period_start"], name="report_chain_key",
            ),  # composite-FK target: successor keeps owner and period
            models.CheckConstraint(
                condition=models.Q(supersedes__isnull=True) | models.Q(supersedes__lt=models.F("id")),
                name="report_supersedes_older",
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__gt=models.F("period_start")), name="report_period_order",
            ),
        ]


class ReportSchedule(models.Model):
    """The User's monthly report time in their own zone (BR-022); only due times after active_from count."""
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    enabled = models.BooleanField(default=False)
    month_day = models.PositiveSmallIntegerField()
    at = models.TimeField()
    active_from = models.DateTimeField(editable=False)
    paused_at = models.DateTimeField(null=True, editable=False)  # set by a restore, cleared by the operator
    version = models.PositiveIntegerField(default=1, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(month_day__gte=1, month_day__lte=28), name="schedule_month_day_range"),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="schedule_version_positive"),
        ]


class JobOccurrence(models.Model):
    """A scheduled job of an owner and month, once each: a report's final result or the attempts at its reminder (BR-022)."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=10, editable=False)  # "report", "reminder"
    period_start = models.DateField(editable=False)
    due_at = models.DateTimeField(editable=False)
    status = models.CharField(max_length=10, editable=False)  # report: "done", "failed"; reminder: see below
    report = models.ForeignKey(MonthlyReport, null=True, editable=False, on_delete=models.PROTECT, related_name="+")
    attempts = models.PositiveSmallIntegerField(default=0, editable=False)  # 0 for reports
    claimed_at = models.DateTimeField(null=True, editable=False)  # start of a reminder's last attempt
    resolved_at = models.DateTimeField(null=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "kind", "period_start"], name="job_once_per_period"),
            models.CheckConstraint(
                condition=models.Q(kind="report", attempts=0, claimed_at__isnull=True) & (
                    models.Q(status="done", report__isnull=False) | models.Q(status="failed", report__isnull=True)
                )
                | models.Q(kind="reminder", attempts__gte=1, attempts__lte=3, claimed_at__isnull=False, report__isnull=True,
                           status__in=["sending", "sent", "failed", "uncertain"]),
                name="job_done_has_report",
            ),
            models.CheckConstraint(
                condition=models.Q(status="sending", resolved_at__isnull=True)
                | (~models.Q(status="sending") & models.Q(resolved_at__isnull=False)),
                name="job_resolved_unless_sending",
            ),
        ]


class MovementConfirmation(models.Model):
    """Append-only owner statement that every money flow between two points is recorded (BR-018).

    It counts only while the digest computed from the current records equals source_digest.
    """
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    start_snapshot = models.ForeignKey(WealthSnapshot, on_delete=models.PROTECT, related_name="+")
    end_snapshot = models.ForeignKey(WealthSnapshot, on_delete=models.PROTECT, related_name="+")
    source_digest = models.CharField(max_length=64, editable=False)
    confirmed_at = models.DateTimeField(editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["owner", "start_snapshot", "end_snapshot", "source_digest"], name="confirmation_once",
            ),
            models.CheckConstraint(
                condition=~models.Q(start_snapshot=models.F("end_snapshot")), name="confirmation_distinct_snapshots",
            ),
        ]


class Goal(models.Model):
    """Owner-scoped savings goal in the reporting currency; adds no wealth and locks no money (BR-020)."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=100)
    target_minor = models.BigIntegerField()
    target_date = models.DateField()
    closed_at = models.DateTimeField(null=True, blank=True, editable=False)
    version = models.PositiveIntegerField(default=1, editable=False)
    created_at = models.DateTimeField(editable=False)
    submission_key = models.UUIDField(editable=False)
    fingerprint = models.CharField(max_length=64, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "submission_key"], name="goal_owner_submission_key"),
            models.UniqueConstraint(fields=["id", "owner"], name="goal_id_owner"),  # composite-FK target
            models.CheckConstraint(
                condition=models.Q(target_minor__gte=1, target_minor__lte=MAX_MINOR), name="goal_target_range",
            ),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="goal_version_positive"),
        ]


class GoalAccountLink(models.Model):
    """One whole account counted for one goal (BR-020); append-only except setting released_at once."""
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    goal = models.ForeignKey(Goal, on_delete=models.PROTECT, related_name="+")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(editable=False)
    released_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["account"], condition=models.Q(released_at__isnull=True),
                name="goal_link_one_active_per_account",
            ),
        ]


class FinancialProfile(models.Model):
    """Optional monthly estimates in the reporting currency; NULL is unknown, zero is known (BR-021)."""
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    income_minor = models.BigIntegerField(null=True, blank=True)
    expenses_minor = models.BigIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(editable=False)
    reviewed_at = models.DateTimeField(editable=False)
    version = models.PositiveIntegerField(default=1, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(income_minor__gte=0, income_minor__lte=MAX_MINOR), name="profile_income_range",
            ),
            models.CheckConstraint(
                condition=models.Q(expenses_minor__gte=0, expenses_minor__lte=MAX_MINOR), name="profile_expenses_range",
            ),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="profile_version_positive"),
        ]
