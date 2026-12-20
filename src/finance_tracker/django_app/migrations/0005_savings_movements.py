"""TASK-028: savings movement annotations and their PostgreSQL same-owner integrity."""

import django.db.models.deletion
import finance_tracker.django_app.fields
from django.conf import settings
from django.db import migrations, models

# ft_append_only() comes from migration 0002.
POSTGRES_FORWARD = [
    """ALTER TABLE django_app_savingsmovement
       ADD CONSTRAINT movement_account_same_owner FOREIGN KEY (account_id, owner_id)
       REFERENCES django_app_account (id, owner_id)""",
    """ALTER TABLE django_app_savingsmovement
       ADD CONSTRAINT movement_counter_account_same_owner FOREIGN KEY (counter_account_id, owner_id)
       REFERENCES django_app_account (id, owner_id)""",
    """ALTER TABLE django_app_savingsmovement
       ADD CONSTRAINT movement_batch_same_owner FOREIGN KEY (batch_id, owner_id)
       REFERENCES django_app_updatebatch (id, owner_id)""",
    """CREATE FUNCTION ft_movement_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF TG_OP = 'DELETE' THEN
           RAISE EXCEPTION '%% rows are append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         IF (NEW.id, NEW.owner_id, NEW.account_id, NEW.batch_id, NEW.kind, NEW.amount,
             NEW.effective_date, NEW.counter_account_id, NEW.recorded_at)
            IS DISTINCT FROM
            (OLD.id, OLD.owner_id, OLD.account_id, OLD.batch_id, OLD.kind, OLD.amount,
             OLD.effective_date, OLD.counter_account_id, OLD.recorded_at)
            OR (OLD.withdrawn_at IS NOT NULL AND NEW.withdrawn_at IS DISTINCT FROM OLD.withdrawn_at) THEN
           RAISE EXCEPTION '%% rows are append-only except setting withdrawn_at once', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER movement_append_only BEFORE UPDATE OR DELETE ON django_app_savingsmovement
       FOR EACH ROW EXECUTE FUNCTION ft_movement_append_only()""",
    """CREATE TRIGGER movement_no_truncate BEFORE TRUNCATE ON django_app_savingsmovement
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
]

POSTGRES_REVERSE = [
    "DROP TRIGGER movement_no_truncate ON django_app_savingsmovement",
    "DROP TRIGGER movement_append_only ON django_app_savingsmovement",
    "DROP FUNCTION ft_movement_append_only()",
    "ALTER TABLE django_app_savingsmovement DROP CONSTRAINT movement_batch_same_owner",
    "ALTER TABLE django_app_savingsmovement DROP CONSTRAINT movement_counter_account_same_owner",
    "ALTER TABLE django_app_savingsmovement DROP CONSTRAINT movement_account_same_owner",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0004_account_archive"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SavingsMovement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(max_length=12)),
                ("amount", finance_tracker.django_app.fields.ExactDecimalField(decimal_places=8, max_digits=38)),
                ("effective_date", models.DateField()),
                ("withdrawn_at", models.DateTimeField(blank=True, editable=False, null=True)),
                ("recorded_at", models.DateTimeField(editable=False)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="movements", to="django_app.account")),
                ("batch", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="movements", to="django_app.updatebatch")),
                ("counter_account", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="counter_movements", to="django_app.account")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("amount__gt", 0)),
                        name="movement_amount_positive",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["contribution", "withdrawal", "internal_in", "internal_out"])),
                        name="movement_known_kind",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind__in", ("internal_in", "internal_out")), ("counter_account__isnull", False)),
                            models.Q(models.Q(("kind__in", ("internal_in", "internal_out")), _negated=True), ("counter_account__isnull", True)),
                            _connector="OR",
                        ),
                        name="movement_internal_counter_account",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("counter_account__isnull", True),
                            models.Q(("counter_account", models.F("account")), _negated=True),
                            _connector="OR",
                        ),
                        name="movement_distinct_counter_account",
                    ),
                ],
            },
        ),
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
