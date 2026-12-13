"""TASK-004A2: account kind, owned assets, holding observations and their PostgreSQL integrity."""

import django.db.models.deletion
import finance_tracker.django_app.fields
from django.conf import settings
from django.db import migrations, models


# ft_append_only() comes from migration 0002.
POSTGRES_FORWARD = [
    """ALTER TABLE django_app_holdingobservation
       ADD CONSTRAINT holding_account_same_owner FOREIGN KEY (account_id, owner_id)
       REFERENCES django_app_account (id, owner_id)""",
    """ALTER TABLE django_app_holdingobservation
       ADD CONSTRAINT holding_asset_same_owner FOREIGN KEY (asset_id, owner_id)
       REFERENCES django_app_asset (id, owner_id)""",
    """ALTER TABLE django_app_holdingobservation
       ADD CONSTRAINT holding_batch_same_owner FOREIGN KEY (batch_id, owner_id)
       REFERENCES django_app_updatebatch (id, owner_id)""",
    """ALTER TABLE django_app_holdingobservation
       ADD CONSTRAINT holding_supersedes_same_chain
       FOREIGN KEY (supersedes_id, owner_id, account_id, asset_id, effective_date)
       REFERENCES django_app_holdingobservation (id, owner_id, account_id, asset_id, effective_date)""",
    """CREATE TRIGGER holding_append_only BEFORE UPDATE OR DELETE ON django_app_holdingobservation
       FOR EACH ROW EXECUTE FUNCTION ft_append_only()""",
    """CREATE TRIGGER holding_no_truncate BEFORE TRUNCATE ON django_app_holdingobservation
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
    # FR-004: what a referenced asset counts cannot change. These columns are in a unique key, so the
    # UPDATE's row lock also waits for an uncommitted holding insert that references the asset.
    """CREATE FUNCTION ft_asset_identity_lock() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF (NEW.kind, NEW.currency, NEW.unit, NEW.karat) IS DISTINCT FROM (OLD.kind, OLD.currency, OLD.unit, OLD.karat)
            AND EXISTS (SELECT 1 FROM django_app_holdingobservation WHERE asset_id = OLD.id) THEN
           RAISE EXCEPTION 'a referenced asset keeps its kind, currency, unit and karat' USING ERRCODE = 'check_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER asset_identity_lock BEFORE UPDATE ON django_app_asset
       FOR EACH ROW EXECUTE FUNCTION ft_asset_identity_lock()""",
]

POSTGRES_REVERSE = [
    "DROP TRIGGER asset_identity_lock ON django_app_asset",
    "DROP FUNCTION ft_asset_identity_lock()",
    "DROP TRIGGER holding_no_truncate ON django_app_holdingobservation",
    "DROP TRIGGER holding_append_only ON django_app_holdingobservation",
    "ALTER TABLE django_app_holdingobservation DROP CONSTRAINT holding_supersedes_same_chain",
    "ALTER TABLE django_app_holdingobservation DROP CONSTRAINT holding_batch_same_owner",
    "ALTER TABLE django_app_holdingobservation DROP CONSTRAINT holding_asset_same_owner",
    "ALTER TABLE django_app_holdingobservation DROP CONSTRAINT holding_account_same_owner",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ('django_app', '0002_update_batches_and_revisions'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Asset',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(editable=False, max_length=8)),
                ('currency', models.CharField(blank=True, editable=False, max_length=3)),
                ('unit', models.CharField(blank=True, editable=False, max_length=6)),
                ('karat', models.PositiveSmallIntegerField(default=0, editable=False)),
            ],
        ),
        migrations.CreateModel(
            name='HoldingObservation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('quantity', finance_tracker.django_app.fields.ExactDecimalField(decimal_places=8, max_digits=38)),
                ('effective_date', models.DateField()),
                ('recorded_at', models.DateTimeField(editable=False)),
                ('reason', models.CharField(blank=True, max_length=200)),
            ],
        ),
        migrations.RemoveConstraint(
            model_name='account',
            name='prototype_savings_only',
        ),
        migrations.AddConstraint(
            model_name='account',
            constraint=models.CheckConstraint(condition=models.Q(('kind__in', ['savings', 'investment'])), name='account_known_kind'),
        ),
        migrations.AddField(
            model_name='asset',
            name='owner',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='holdingobservation',
            name='account',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='holdings', to='django_app.account'),
        ),
        migrations.AddField(
            model_name='holdingobservation',
            name='asset',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='observations', to='django_app.asset'),
        ),
        migrations.AddField(
            model_name='holdingobservation',
            name='batch',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='holdings', to='django_app.updatebatch'),
        ),
        migrations.AddField(
            model_name='holdingobservation',
            name='owner',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='+', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='holdingobservation',
            name='supersedes',
            field=models.OneToOneField(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='successor', to='django_app.holdingobservation'),
        ),
        migrations.AddConstraint(
            model_name='asset',
            constraint=models.UniqueConstraint(fields=('owner', 'kind', 'currency', 'unit', 'karat'), name='asset_owner_identity'),
        ),
        migrations.AddConstraint(
            model_name='asset',
            constraint=models.UniqueConstraint(fields=('id', 'owner'), name='asset_id_owner'),
        ),
        migrations.AddConstraint(
            model_name='asset',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('currency__in', ('TRY', 'USD', 'EUR')), ('karat', 0), ('kind', 'currency'), ('unit', '')), models.Q(('currency', ''), ('karat', 0), ('kind', 'gold'), ('unit', 'gram')), models.Q(('currency', ''), ('karat__in', (14, 18, 22, 24)), ('kind', 'gold'), ('unit__in', ['ceyrek', 'yarim', 'tam'])), _connector='OR'), name='asset_known_combination'),
        ),
        migrations.AddConstraint(
            model_name='holdingobservation',
            constraint=models.CheckConstraint(condition=models.Q(('quantity__gte', 0)), name='holding_quantity_nonnegative'),
        ),
        migrations.AddConstraint(
            model_name='holdingobservation',
            constraint=models.UniqueConstraint(condition=models.Q(('supersedes__isnull', True)), fields=('account', 'asset', 'effective_date'), name='holding_one_root_per_date'),
        ),
        migrations.AddConstraint(
            model_name='holdingobservation',
            constraint=models.UniqueConstraint(fields=('id', 'owner', 'account', 'asset', 'effective_date'), name='holding_chain_key'),
        ),
        migrations.AddConstraint(
            model_name='holdingobservation',
            constraint=models.CheckConstraint(condition=models.Q(('supersedes__isnull', True), models.Q(('reason', ''), _negated=True), _connector='OR'), name='holding_correction_reason'),
        ),
        migrations.AddConstraint(
            model_name='holdingobservation',
            constraint=models.CheckConstraint(condition=models.Q(('supersedes__isnull', True), ('supersedes__lt', models.F('id')), _connector='OR'), name='holding_supersedes_older'),
        ),
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
