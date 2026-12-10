"""Owner-scoped ORM subset: accounts, update batches and revisable balance observations.

Same-owner integrity beyond the simple owner FKs is enforced on PostgreSQL by composite
foreign keys and append-only triggers added in migration 0002 (SQLite keeps the checks
below plus the services). All records are disposable and synthetic until M-007.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from finance_tracker.finance_rules import CURRENCY_SCALES

from .account_rules import MAX_MINOR


class UserSettings(models.Model):
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reporting_currency = models.CharField(max_length=3)
    minor_unit_scale = models.PositiveSmallIntegerField()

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
    kind = models.CharField(max_length=10, default="savings", editable=False)
    version = models.PositiveIntegerField(default=1, editable=False)  # bumped by every committed write
    created_at = models.DateTimeField(editable=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["owner", "normalized_name"], name="prototype_owner_account_name"),
            models.UniqueConstraint(fields=["id", "owner"], name="account_id_owner"),  # composite-FK target
            models.CheckConstraint(condition=models.Q(kind="savings"), name="prototype_savings_only"),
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
        ]
