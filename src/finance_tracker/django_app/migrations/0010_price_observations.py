"""TASK-008A: dated manual price observations and PostgreSQL same-owner and chain integrity."""

import django.db.models.deletion
import finance_tracker.django_app.fields
from django.conf import settings
from django.db import migrations, models

# ft_append_only() comes from migration 0002.
POSTGRES_FORWARD = [
    """ALTER TABLE django_app_priceobservation
       ADD CONSTRAINT price_asset_same_owner FOREIGN KEY (asset_id, owner_id)
       REFERENCES django_app_asset (id, owner_id)""",
    """ALTER TABLE django_app_priceobservation
       ADD CONSTRAINT price_batch_same_owner FOREIGN KEY (batch_id, owner_id)
       REFERENCES django_app_updatebatch (id, owner_id)""",
    """ALTER TABLE django_app_priceobservation
       ADD CONSTRAINT price_supersedes_same_chain
       FOREIGN KEY (supersedes_id, owner_id, asset_id, effective_date)
       REFERENCES django_app_priceobservation (id, owner_id, asset_id, effective_date)""",
    """CREATE TRIGGER price_append_only BEFORE UPDATE OR DELETE ON django_app_priceobservation
       FOR EACH ROW EXECUTE FUNCTION ft_append_only()""",
    """CREATE TRIGGER price_no_truncate BEFORE TRUNCATE ON django_app_priceobservation
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
]

POSTGRES_REVERSE = [
    "DROP TRIGGER price_no_truncate ON django_app_priceobservation",
    "DROP TRIGGER price_append_only ON django_app_priceobservation",
    "ALTER TABLE django_app_priceobservation DROP CONSTRAINT price_supersedes_same_chain",
    "ALTER TABLE django_app_priceobservation DROP CONSTRAINT price_batch_same_owner",
    "ALTER TABLE django_app_priceobservation DROP CONSTRAINT price_asset_same_owner",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0009_notifications"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PriceObservation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("unit_price", finance_tracker.django_app.fields.ExactDecimalField(decimal_places=8, max_digits=38)),
                ("effective_date", models.DateField()),
                ("recorded_at", models.DateTimeField(editable=False)),
                ("reason", models.CharField(blank=True, max_length=200)),
                ("asset", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="prices", to="django_app.asset")),
                ("batch", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="prices", to="django_app.updatebatch")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("supersedes", models.OneToOneField(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="successor", to="django_app.priceobservation")),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("unit_price__gt", 0)), name="price_unit_price_positive"),
                    models.UniqueConstraint(
                        condition=models.Q(("supersedes__isnull", True)),
                        fields=("asset", "effective_date"),
                        name="price_one_root_per_date",
                    ),
                    models.UniqueConstraint(
                        fields=("id", "owner", "asset", "effective_date"),
                        name="price_chain_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("supersedes__isnull", True), models.Q(("reason", ""), _negated=True), _connector="OR"),
                        name="price_correction_reason",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("supersedes__isnull", True), ("supersedes__lt", models.F("id")), _connector="OR"),
                        name="price_supersedes_older",
                    ),
                ],
            },
        ),
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
