"""TASK-042: observation origin, recurring flows, occurrences and PostgreSQL integrity."""

import django.db.models.deletion
import finance_tracker.django_app.fields
from django.conf import settings
from django.db import migrations, models

# ft_append_only() comes from migration 0002.
POSTGRES_FORWARD = [
    """ALTER TABLE django_app_recurringflow
       ADD CONSTRAINT recurring_flow_account_same_owner FOREIGN KEY (account_id, owner_id)
       REFERENCES django_app_account (id, owner_id)""",
    """ALTER TABLE django_app_recurringoccurrence
       ADD CONSTRAINT recurring_occurrence_flow_same_owner FOREIGN KEY (flow_id, owner_id)
       REFERENCES django_app_recurringflow (id, owner_id)""",
    """ALTER TABLE django_app_recurringoccurrence
       ADD CONSTRAINT recurring_occurrence_posting_batch_same_owner FOREIGN KEY (posting_batch_id, owner_id)
       REFERENCES django_app_updatebatch (id, owner_id)""",
    """ALTER TABLE django_app_recurringoccurrence
       ADD CONSTRAINT recurring_occurrence_undo_batch_same_owner FOREIGN KEY (undo_batch_id, owner_id)
       REFERENCES django_app_updatebatch (id, owner_id)""",
    """CREATE FUNCTION ft_recurring_flow_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF TG_OP = 'DELETE' THEN
           RAISE EXCEPTION '%% rows cannot be deleted', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         IF (NEW.id, NEW.owner_id, NEW.account_id, NEW.submission_key, NEW.created_at)
            IS DISTINCT FROM
            (OLD.id, OLD.owner_id, OLD.account_id, OLD.submission_key, OLD.created_at) THEN
           RAISE EXCEPTION 'recurring flow owner, account, submission_key and created_at are immutable'
             USING ERRCODE = 'restrict_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER recurring_flow_immutable BEFORE UPDATE OR DELETE ON django_app_recurringflow
       FOR EACH ROW EXECUTE FUNCTION ft_recurring_flow_immutable()""",
    """CREATE TRIGGER recurring_flow_no_truncate BEFORE TRUNCATE ON django_app_recurringflow
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
    """CREATE FUNCTION ft_recurring_occurrence_insert() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         f_owner bigint;
         f_account bigint;
         f_weekday smallint;
         f_month_day smallint;
         f_start_date date;
         f_schedule_after date;
         b_owner bigint;
       BEGIN
         SELECT owner_id, account_id, weekday, month_day, start_date, schedule_after
         INTO f_owner, f_account, f_weekday, f_month_day, f_start_date, f_schedule_after
         FROM django_app_recurringflow WHERE id = NEW.flow_id;
         IF NOT FOUND OR f_owner <> NEW.owner_id THEN
           RETURN NEW;
         END IF;
         IF NEW.due_date < f_start_date OR NEW.due_date <= f_schedule_after THEN
           RAISE EXCEPTION 'recurring occurrence due_date must be >= start_date and > schedule_after'
             USING ERRCODE = 'check_violation';
         END IF;
         IF f_weekday IS NOT NULL AND EXTRACT(ISODOW FROM NEW.due_date)::int <> f_weekday THEN
           RAISE EXCEPTION 'recurring occurrence due_date does not match flow weekday'
             USING ERRCODE = 'check_violation';
         END IF;
         IF f_month_day IS NOT NULL AND EXTRACT(DAY FROM NEW.due_date)::int <> f_month_day THEN
           RAISE EXCEPTION 'recurring occurrence due_date does not match flow month_day'
             USING ERRCODE = 'check_violation';
         END IF;
         IF NEW.posting_batch_id IS NOT NULL THEN
           SELECT owner_id INTO b_owner
           FROM django_app_updatebatch WHERE id = NEW.posting_batch_id;
           IF NOT FOUND OR b_owner <> NEW.owner_id THEN
             RETURN NEW;
           END IF;
           IF NOT EXISTS (
             SELECT 1 FROM django_app_savingsmovement
             WHERE batch_id = NEW.posting_batch_id AND account_id = f_account AND owner_id = NEW.owner_id
           ) THEN
             RAISE EXCEPTION 'recurring occurrence posting_batch must hold a movement of the flow account'
               USING ERRCODE = 'check_violation';
           END IF;
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER recurring_occurrence_insert_check BEFORE INSERT ON django_app_recurringoccurrence
       FOR EACH ROW EXECUTE FUNCTION ft_recurring_occurrence_insert()""",
    """CREATE FUNCTION ft_recurring_occurrence_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF TG_OP = 'DELETE' THEN
           RAISE EXCEPTION '%% rows are append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         IF (NEW.id, NEW.owner_id, NEW.flow_id, NEW.due_date, NEW.failure_code,
             NEW.resolved_at, NEW.name, NEW.direction, NEW.amount, NEW.posting_batch_id)
            IS DISTINCT FROM
            (OLD.id, OLD.owner_id, OLD.flow_id, OLD.due_date, OLD.failure_code,
             OLD.resolved_at, OLD.name, OLD.direction, OLD.amount, OLD.posting_batch_id)
            OR NOT (OLD.status = 'posted' AND NEW.status = 'undone'
                    AND OLD.undo_batch_id IS NULL AND NEW.undo_batch_id IS NOT NULL) THEN
           RAISE EXCEPTION '%% rows are append-only except one posted-to-undone transition setting undo_batch',
             TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER recurring_occurrence_append_only BEFORE UPDATE OR DELETE ON django_app_recurringoccurrence
       FOR EACH ROW EXECUTE FUNCTION ft_recurring_occurrence_append_only()""",
    """CREATE TRIGGER recurring_occurrence_no_truncate BEFORE TRUNCATE ON django_app_recurringoccurrence
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
]

POSTGRES_REVERSE = [
    "DROP TRIGGER recurring_occurrence_no_truncate ON django_app_recurringoccurrence",
    "DROP TRIGGER recurring_occurrence_append_only ON django_app_recurringoccurrence",
    "DROP FUNCTION ft_recurring_occurrence_append_only()",
    "DROP TRIGGER recurring_occurrence_insert_check ON django_app_recurringoccurrence",
    "DROP FUNCTION ft_recurring_occurrence_insert()",
    "DROP TRIGGER recurring_flow_no_truncate ON django_app_recurringflow",
    "DROP TRIGGER recurring_flow_immutable ON django_app_recurringflow",
    "DROP FUNCTION ft_recurring_flow_immutable()",
    "ALTER TABLE django_app_recurringoccurrence DROP CONSTRAINT recurring_occurrence_undo_batch_same_owner",
    "ALTER TABLE django_app_recurringoccurrence DROP CONSTRAINT recurring_occurrence_posting_batch_same_owner",
    "ALTER TABLE django_app_recurringoccurrence DROP CONSTRAINT recurring_occurrence_flow_same_owner",
    "ALTER TABLE django_app_recurringflow DROP CONSTRAINT recurring_flow_account_same_owner",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0007_owner_timezone_money_flow"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="balanceobservation",
            name="origin",
            field=models.CharField(
                choices=[("owner", "owner"), ("derived", "derived"), ("automatic", "automatic")],
                db_default="owner",
                default="owner",
                editable=False,
                max_length=9,
            ),
        ),
        migrations.AddField(
            model_name="holdingobservation",
            name="origin",
            field=models.CharField(
                choices=[("owner", "owner"), ("derived", "derived"), ("automatic", "automatic")],
                db_default="owner",
                default="owner",
                editable=False,
                max_length=9,
            ),
        ),
        migrations.AddConstraint(
            model_name="balanceobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("origin__in", ["owner", "derived", "automatic"])),
                name="observation_known_origin",
            ),
        ),
        migrations.AddConstraint(
            model_name="holdingobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("origin__in", ["owner", "derived", "automatic"])),
                name="holding_known_origin",
            ),
        ),
        migrations.CreateModel(
            name="RecurringFlow",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100)),
                ("direction", models.CharField(max_length=8)),
                ("amount", finance_tracker.django_app.fields.ExactDecimalField(decimal_places=8, max_digits=38)),
                ("weekday", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("month_day", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("start_date", models.DateField()),
                ("schedule_after", models.DateField()),
                ("stopped_at", models.DateTimeField(blank=True, editable=False, null=True)),
                ("version", models.PositiveIntegerField(default=1, editable=False)),
                ("created_at", models.DateTimeField(editable=False)),
                ("submission_key", models.UUIDField(editable=False)),
                ("fingerprint", models.CharField(editable=False, max_length=64)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="recurring_flows", to="django_app.account")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("owner", "submission_key"), name="recurring_flow_owner_submission_key",
                    ),
                    models.UniqueConstraint(
                        fields=("id", "owner"), name="recurring_flow_id_owner",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("direction__in", ["add", "withdraw"])),
                        name="recurring_flow_known_direction",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("amount__gt", 0)),
                        name="recurring_flow_amount_positive",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("month_day__isnull", True), ("weekday__gte", 1), ("weekday__isnull", False), ("weekday__lte", 7)),
                            models.Q(("month_day__gte", 1), ("month_day__isnull", False), ("month_day__lte", 28), ("weekday__isnull", True)),
                            _connector="OR",
                        ),
                        name="recurring_flow_valid_schedule",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("version__gte", 1)),
                        name="recurring_flow_version_positive",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="RecurringOccurrence",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("due_date", models.DateField()),
                ("status", models.CharField(max_length=8)),
                ("failure_code", models.CharField(blank=True, default="", max_length=32)),
                ("resolved_at", models.DateTimeField(editable=False)),
                ("name", models.CharField(editable=False, max_length=100)),
                ("direction", models.CharField(editable=False, max_length=8)),
                ("amount", finance_tracker.django_app.fields.ExactDecimalField(decimal_places=8, editable=False, max_digits=38)),
                ("flow", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="occurrences", to="django_app.recurringflow")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("posting_batch", models.OneToOneField(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="recurring_posting", to="django_app.updatebatch")),
                ("undo_batch", models.OneToOneField(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="recurring_undo", to="django_app.updatebatch")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("flow", "due_date"), name="recurring_occurrence_flow_due_date",
                    ),
                    models.UniqueConstraint(
                        fields=("id", "owner"), name="recurring_occurrence_id_owner",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["posted", "failed", "undone"])),
                        name="recurring_occurrence_known_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("direction__in", ["add", "withdraw"])),
                        name="recurring_occurrence_known_direction",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("amount__gt", 0)),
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
                ],
            },
        ),
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
