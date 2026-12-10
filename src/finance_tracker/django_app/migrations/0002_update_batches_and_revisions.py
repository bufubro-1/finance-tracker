"""TASK-003: update batches, versions, observation revisions and PostgreSQL same-owner integrity."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

KNOWN = {"TRY": 2, "USD": 2, "EUR": 2, "GBP": 2, "JPY": 0, "KWD": 3}  # frozen copy of finance_rules

POSTGRES_FORWARD = [
    # Same-owner integrity at the database: a row can only point at a parent with its own owner.
    """ALTER TABLE django_app_balanceobservation
       ADD CONSTRAINT observation_account_same_owner FOREIGN KEY (account_id, owner_id)
       REFERENCES django_app_account (id, owner_id)""",
    """ALTER TABLE django_app_balanceobservation
       ADD CONSTRAINT observation_batch_same_owner FOREIGN KEY (batch_id, owner_id)
       REFERENCES django_app_updatebatch (id, owner_id)""",
    # A revision keeps owner, account and effective date of the row it supersedes.
    """ALTER TABLE django_app_balanceobservation
       ADD CONSTRAINT observation_supersedes_same_chain
       FOREIGN KEY (supersedes_id, owner_id, account_id, effective_date)
       REFERENCES django_app_balanceobservation (id, owner_id, account_id, effective_date)""",
    # Observations and batches are append-only: no UPDATE, DELETE or TRUNCATE rewrites history.
    """CREATE FUNCTION ft_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN RAISE EXCEPTION '%% rows are append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation'; END $$""",
    """CREATE TRIGGER observation_append_only BEFORE UPDATE OR DELETE ON django_app_balanceobservation
       FOR EACH ROW EXECUTE FUNCTION ft_append_only()""",
    """CREATE TRIGGER batch_append_only BEFORE UPDATE OR DELETE ON django_app_updatebatch
       FOR EACH ROW EXECUTE FUNCTION ft_append_only()""",
    """CREATE TRIGGER observation_no_truncate BEFORE TRUNCATE ON django_app_balanceobservation
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
    """CREATE TRIGGER batch_no_truncate BEFORE TRUNCATE ON django_app_updatebatch
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
    # FR-002: once an owner has an account the settings row cannot be changed, deleted, re-inserted or re-assigned.
    """CREATE FUNCTION ft_currency_lock() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF TG_OP = 'INSERT' THEN
           IF EXISTS (SELECT 1 FROM django_app_account WHERE owner_id = NEW.owner_id) THEN
             RAISE EXCEPTION 'reporting currency is fixed once the owner has an account' USING ERRCODE = 'check_violation';
           END IF;
           RETURN NEW;
         END IF;
         IF EXISTS (SELECT 1 FROM django_app_account WHERE owner_id = OLD.owner_id)
            AND (TG_OP = 'DELETE'
                 OR NEW.owner_id IS DISTINCT FROM OLD.owner_id
                 OR (NEW.reporting_currency, NEW.minor_unit_scale) IS DISTINCT FROM (OLD.reporting_currency, OLD.minor_unit_scale)) THEN
           RAISE EXCEPTION 'reporting currency is fixed once the owner has an account' USING ERRCODE = 'check_violation';
         END IF;
         IF TG_OP = 'UPDATE' AND NEW.owner_id IS DISTINCT FROM OLD.owner_id
            AND EXISTS (SELECT 1 FROM django_app_account WHERE owner_id = NEW.owner_id) THEN
           RAISE EXCEPTION 'reporting currency is fixed once the owner has an account' USING ERRCODE = 'check_violation';
         END IF;
         IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER usersettings_currency_lock BEFORE INSERT OR UPDATE OR DELETE ON django_app_usersettings
       FOR EACH ROW EXECUTE FUNCTION ft_currency_lock()""",
]

POSTGRES_REVERSE = [
    "DROP TRIGGER usersettings_currency_lock ON django_app_usersettings",
    "DROP FUNCTION ft_currency_lock()",
    "DROP TRIGGER batch_no_truncate ON django_app_updatebatch",
    "DROP TRIGGER observation_no_truncate ON django_app_balanceobservation",
    "DROP TRIGGER batch_append_only ON django_app_updatebatch",
    "DROP TRIGGER observation_append_only ON django_app_balanceobservation",
    "DROP FUNCTION ft_append_only()",
    "ALTER TABLE django_app_balanceobservation DROP CONSTRAINT observation_supersedes_same_chain",
    "ALTER TABLE django_app_balanceobservation DROP CONSTRAINT observation_batch_same_owner",
    "ALTER TABLE django_app_balanceobservation DROP CONSTRAINT observation_account_same_owner",
]


def carry_over(apps, schema_editor):
    """Existing local rows: each account's creation key becomes its batch; the opening joins it."""
    Account = apps.get_model("django_app", "Account")
    Batch = apps.get_model("django_app", "UpdateBatch")
    Observation = apps.get_model("django_app", "BalanceObservation")
    for account in Account.objects.all():
        batch = Batch.objects.create(
            owner_id=account.owner_id, submission_key=account.creation_key,
            fingerprint=account.creation_fingerprint, recorded_at=account.created_at,
        )
        Observation.objects.filter(account=account).update(owner_id=account.owner_id, batch=batch)


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="UpdateBatch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("submission_key", models.UUIDField(editable=False)),
                ("fingerprint", models.CharField(editable=False, max_length=64)),
                ("recorded_at", models.DateTimeField(editable=False)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddConstraint(
            model_name="updatebatch",
            constraint=models.UniqueConstraint(fields=("owner", "submission_key"), name="batch_owner_submission_key"),
        ),
        migrations.AddConstraint(
            model_name="updatebatch",
            constraint=models.UniqueConstraint(fields=("id", "owner"), name="batch_id_owner"),
        ),
        migrations.AddField(
            model_name="account",
            name="version",
            field=models.PositiveIntegerField(default=1, editable=False),
        ),
        migrations.AddField(
            model_name="balanceobservation",
            name="owner",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="balanceobservation",
            name="batch",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="observations", to="django_app.updatebatch"),
        ),
        migrations.AddField(
            model_name="balanceobservation",
            name="supersedes",
            field=models.OneToOneField(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="successor", to="django_app.balanceobservation"),
        ),
        migrations.AddField(
            model_name="balanceobservation",
            name="reason",
            field=models.CharField(blank=True, default="", max_length=200),
            preserve_default=False,
        ),
        migrations.RunPython(carry_over, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="balanceobservation",
            name="owner",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AlterField(
            model_name="balanceobservation",
            name="batch",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="observations", to="django_app.updatebatch"),
        ),
        migrations.RemoveConstraint(model_name="account", name="prototype_owner_creation_key"),
        migrations.RemoveField(model_name="account", name="creation_key"),
        migrations.RemoveField(model_name="account", name="creation_fingerprint"),
        migrations.RemoveConstraint(model_name="balanceobservation", name="prototype_one_opening_per_account"),
        migrations.RemoveConstraint(model_name="usersettings", name="prototype_usd_scale_two"),
        migrations.AddConstraint(
            model_name="account",
            constraint=models.UniqueConstraint(fields=("id", "owner"), name="account_id_owner"),
        ),
        migrations.AddConstraint(
            model_name="account",
            constraint=models.CheckConstraint(condition=models.Q(version__gte=1), name="account_version_positive"),
        ),
        migrations.AddConstraint(
            model_name="balanceobservation",
            constraint=models.UniqueConstraint(
                condition=models.Q(supersedes__isnull=True), fields=("account", "effective_date"),
                name="observation_one_root_per_date",
            ),
        ),
        migrations.AddConstraint(
            model_name="balanceobservation",
            constraint=models.UniqueConstraint(fields=("id", "owner", "account", "effective_date"), name="observation_chain_key"),
        ),
        migrations.AddConstraint(
            model_name="balanceobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("supersedes__isnull", True), models.Q(("reason", ""), _negated=True), _connector="OR"),
                name="observation_correction_reason",
            ),
        ),
        migrations.AddConstraint(
            model_name="balanceobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("supersedes__isnull", True), ("supersedes__lt", models.F("id")), _connector="OR"),
                name="observation_supersedes_older",
            ),
        ),
        migrations.AddConstraint(
            model_name="usersettings",
            constraint=models.CheckConstraint(
                condition=models.Q(*(models.Q(reporting_currency=c, minor_unit_scale=s) for c, s in KNOWN.items()), _connector="OR"),
                name="usersettings_known_currency_scale",
            ),
        ),
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
