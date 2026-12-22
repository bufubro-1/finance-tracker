"""TASK-010: immutable wealth snapshots, their lines and interval confirmations with PostgreSQL integrity.

Reversing drops all three tables with their rows; the records they were made from stay.
"""

import django.db.models.deletion
import finance_tracker.django_app.fields
from django.conf import settings
from django.db import migrations, models


# ft_append_only() comes from migration 0002. These composite keys check nothing when a column is NULL;
# the check constraints of SnapshotLine therefore keep every source together with its date.
POSTGRES_FORWARD = [
    """ALTER TABLE django_app_wealthsnapshot
       ADD CONSTRAINT snapshot_supersedes_same_chain FOREIGN KEY (supersedes_id, owner_id, as_of_date)
       REFERENCES django_app_wealthsnapshot (id, owner_id, as_of_date)""",
    """ALTER TABLE django_app_snapshotline
       ADD CONSTRAINT snapshotline_snapshot_same_owner FOREIGN KEY (snapshot_id, owner_id)
       REFERENCES django_app_wealthsnapshot (id, owner_id)""",
    """ALTER TABLE django_app_snapshotline
       ADD CONSTRAINT snapshotline_account_same_owner FOREIGN KEY (account_id, owner_id)
       REFERENCES django_app_account (id, owner_id)""",
    """ALTER TABLE django_app_snapshotline
       ADD CONSTRAINT snapshotline_asset_same_owner FOREIGN KEY (asset_id, owner_id)
       REFERENCES django_app_asset (id, owner_id)""",
    """ALTER TABLE django_app_snapshotline
       ADD CONSTRAINT snapshotline_balance_same_source
       FOREIGN KEY (balance_observation_id, owner_id, account_id, observation_date)
       REFERENCES django_app_balanceobservation (id, owner_id, account_id, effective_date)""",
    """ALTER TABLE django_app_snapshotline
       ADD CONSTRAINT snapshotline_holding_same_source
       FOREIGN KEY (holding_observation_id, owner_id, account_id, asset_id, observation_date)
       REFERENCES django_app_holdingobservation (id, owner_id, account_id, asset_id, effective_date)""",
    """ALTER TABLE django_app_snapshotline
       ADD CONSTRAINT snapshotline_price_same_source
       FOREIGN KEY (price_observation_id, owner_id, asset_id, price_date)
       REFERENCES django_app_priceobservation (id, owner_id, asset_id, effective_date)""",
    """ALTER TABLE django_app_movementconfirmation
       ADD CONSTRAINT confirmation_start_same_owner FOREIGN KEY (start_snapshot_id, owner_id)
       REFERENCES django_app_wealthsnapshot (id, owner_id)""",
    """ALTER TABLE django_app_movementconfirmation
       ADD CONSTRAINT confirmation_end_same_owner FOREIGN KEY (end_snapshot_id, owner_id)
       REFERENCES django_app_wealthsnapshot (id, owner_id)""",
] + [
    statement
    for prefix, table in (("snapshot", "wealthsnapshot"), ("snapshotline", "snapshotline"),
                          ("confirmation", "movementconfirmation"))
    for statement in (
        f"""CREATE TRIGGER {prefix}_append_only BEFORE UPDATE OR DELETE ON django_app_{table}
            FOR EACH ROW EXECUTE FUNCTION ft_append_only()""",
        f"""CREATE TRIGGER {prefix}_no_truncate BEFORE TRUNCATE ON django_app_{table}
            FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
    )
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0011_fetched_prices"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="WealthSnapshot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("as_of_date", models.DateField()),
                ("generated_at", models.DateTimeField(editable=False)),
                ("currency", models.CharField(editable=False, max_length=3)),
                ("minor_unit_scale", models.PositiveSmallIntegerField(editable=False)),
                ("calculation_version", models.PositiveSmallIntegerField(editable=False)),
                ("subtotal_minor", models.BigIntegerField(editable=False, null=True)),
                ("unknown_count", models.PositiveIntegerField(editable=False)),
                ("stale_count", models.PositiveIntegerField(editable=False)),
                ("source_digest", models.CharField(editable=False, max_length=64)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("supersedes", models.OneToOneField(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="successor", to="django_app.wealthsnapshot")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(condition=models.Q(("supersedes__isnull", True)), fields=("owner", "as_of_date"), name="snapshot_one_root_per_date"),
                    models.UniqueConstraint(fields=("id", "owner"), name="snapshot_id_owner"),
                    models.UniqueConstraint(fields=("id", "owner", "as_of_date"), name="snapshot_chain_key"),
                    models.CheckConstraint(condition=models.Q(("supersedes__isnull", True), ("supersedes__lt", models.F("id")), _connector="OR"), name="snapshot_supersedes_older"),
                    models.CheckConstraint(condition=models.Q(("subtotal_minor__isnull", True), models.Q(("subtotal_minor__gte", 0), ("subtotal_minor__lte", 9223372036854775807)), _connector="OR"), name="snapshot_subtotal_range"),
                ],
            },
        ),
        migrations.CreateModel(
            name="SnapshotLine",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("account_name", models.CharField(editable=False, max_length=100)),
                ("unit", models.CharField(editable=False, max_length=4)),
                ("quantity", finance_tracker.django_app.fields.ExactDecimalField(decimal_places=8, editable=False, max_digits=38, null=True)),
                ("unit_price", finance_tracker.django_app.fields.ExactDecimalField(decimal_places=8, editable=False, max_digits=38, null=True)),
                ("price_date", models.DateField(editable=False, null=True)),
                ("value_minor", models.BigIntegerField(editable=False, null=True)),
                ("observation_date", models.DateField(editable=False, null=True)),
                ("stale", models.BooleanField(default=False, editable=False)),
                ("issue", models.CharField(blank=True, editable=False, max_length=15)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.account")),
                ("asset", models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.asset")),
                ("balance_observation", models.ForeignKey(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.balanceobservation")),
                ("holding_observation", models.ForeignKey(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.holdingobservation")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("price_observation", models.ForeignKey(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.priceobservation")),
                ("snapshot", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="lines", to="django_app.wealthsnapshot")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(condition=models.Q(("asset__isnull", True)), fields=("snapshot", "account"), name="snapshotline_one_cash_line"),
                    models.UniqueConstraint(fields=("snapshot", "account", "asset"), name="snapshotline_one_asset_line"),
                    models.CheckConstraint(condition=models.Q(("issue__in", ("", "missing_balance", "missing_price", "overflow"))), name="snapshotline_known_issue"),
                    models.CheckConstraint(condition=models.Q(models.Q(("issue", ""), ("value_minor__gte", 0), ("value_minor__isnull", False), ("value_minor__lte", 9223372036854775807)), models.Q(models.Q(("issue", ""), _negated=True), ("value_minor__isnull", True)), _connector="OR"), name="snapshotline_value_or_issue"),
                    models.CheckConstraint(condition=models.Q(models.Q(("asset__isnull", True), ("balance_observation__isnull", True), ("holding_observation__isnull", True), ("issue", "missing_balance"), ("observation_date__isnull", True), ("price_observation__isnull", True), ("quantity__isnull", True)), models.Q(models.Q(("issue", "missing_balance"), _negated=True), ("observation_date__isnull", False), ("quantity__isnull", False), models.Q(models.Q(("asset__isnull", True), ("balance_observation__isnull", False), ("holding_observation__isnull", True), ("price_observation__isnull", True)), models.Q(("asset__isnull", False), ("balance_observation__isnull", True), ("holding_observation__isnull", False)), _connector="OR")), _connector="OR"), name="snapshotline_one_source"),
                    models.CheckConstraint(condition=models.Q(models.Q(("price_date__isnull", True), ("price_observation__isnull", True), ("unit_price__isnull", True)), models.Q(("price_date__isnull", False), ("price_observation__isnull", False), ("unit_price__isnull", False)), _connector="OR"), name="snapshotline_price_with_date"),
                ],
            },
        ),
        migrations.CreateModel(
            name="MovementConfirmation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("source_digest", models.CharField(editable=False, max_length=64)),
                ("confirmed_at", models.DateTimeField(editable=False)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("end_snapshot", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.wealthsnapshot")),
                ("start_snapshot", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.wealthsnapshot")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("owner", "start_snapshot", "end_snapshot", "source_digest"), name="confirmation_once"),
                    models.CheckConstraint(condition=models.Q(("start_snapshot", models.F("end_snapshot")), _negated=True), name="confirmation_distinct_snapshots"),
                ],
            },
        ),
        # Reversing drops the tables, and their keys and triggers with them.
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), migrations.RunPython.noop),
    ]
