"""TASK-044: single-unit accounts and PostgreSQL unit/observation/movement integrity."""

from django.db import migrations, models

POSTGRES_FORWARD = [
    """CREATE FUNCTION ft_account_unit_lock() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF NEW.unit IS DISTINCT FROM OLD.unit THEN
           RAISE EXCEPTION 'account unit cannot be changed' USING ERRCODE = 'check_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER account_unit_lock BEFORE UPDATE ON django_app_account
       FOR EACH ROW EXECUTE FUNCTION ft_account_unit_lock()""",
    """CREATE FUNCTION ft_balance_observation_unit() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         acct_owner bigint;
         acct_unit varchar(4);
         rep_currency varchar(3);
       BEGIN
         SELECT owner_id, unit INTO acct_owner, acct_unit
         FROM django_app_account WHERE id = NEW.account_id;
         IF NOT FOUND OR acct_owner <> NEW.owner_id THEN
           RETURN NEW;
         END IF;
         SELECT reporting_currency INTO rep_currency
         FROM django_app_usersettings WHERE owner_id = NEW.owner_id;
         IF rep_currency IS NULL OR acct_unit <> rep_currency THEN
           RAISE EXCEPTION 'balance observation requires account unit to match reporting currency'
             USING ERRCODE = 'check_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER balance_observation_unit_check BEFORE INSERT ON django_app_balanceobservation
       FOR EACH ROW EXECUTE FUNCTION ft_balance_observation_unit()""",
    """CREATE FUNCTION ft_holding_observation_unit() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         acct_owner bigint;
         acct_unit varchar(4);
         asset_owner bigint;
         asset_kind varchar(8);
         asset_currency varchar(3);
         asset_unit varchar(6);
         asset_karat smallint;
         rep_currency varchar(3);
       BEGIN
         SELECT owner_id, unit INTO acct_owner, acct_unit
         FROM django_app_account WHERE id = NEW.account_id;
         IF NOT FOUND OR acct_owner <> NEW.owner_id THEN
           RETURN NEW;
         END IF;
         SELECT owner_id, kind, currency, unit, karat
         INTO asset_owner, asset_kind, asset_currency, asset_unit, asset_karat
         FROM django_app_asset WHERE id = NEW.asset_id;
         IF NOT FOUND OR asset_owner <> NEW.owner_id THEN
           RETURN NEW;
         END IF;
         SELECT reporting_currency INTO rep_currency
         FROM django_app_usersettings WHERE owner_id = NEW.owner_id;
         IF rep_currency IS NULL OR acct_unit = rep_currency THEN
           RAISE EXCEPTION 'holding observation is not allowed on a reporting-currency account'
             USING ERRCODE = 'check_violation';
         END IF;
         IF acct_unit = 'gold' THEN
           IF NOT (asset_kind = 'gold' AND asset_currency = '' AND asset_unit = 'gram' AND asset_karat = 0) THEN
             RAISE EXCEPTION 'holding observation asset must match account unit'
               USING ERRCODE = 'check_violation';
           END IF;
         ELSE
           IF NOT (asset_kind = 'currency' AND asset_currency = acct_unit AND asset_unit = '' AND asset_karat = 0) THEN
             RAISE EXCEPTION 'holding observation asset must match account unit'
               USING ERRCODE = 'check_violation';
           END IF;
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER holding_observation_unit_check BEFORE INSERT ON django_app_holdingobservation
       FOR EACH ROW EXECUTE FUNCTION ft_holding_observation_unit()""",
    """CREATE FUNCTION ft_movement_same_unit() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         acct_owner bigint;
         acct_unit varchar(4);
         counter_owner bigint;
         counter_unit varchar(4);
       BEGIN
         IF NEW.counter_account_id IS NULL THEN
           RETURN NEW;
         END IF;
         SELECT owner_id, unit INTO acct_owner, acct_unit
         FROM django_app_account WHERE id = NEW.account_id;
         IF NOT FOUND OR acct_owner <> NEW.owner_id THEN
           RETURN NEW;
         END IF;
         SELECT owner_id, unit INTO counter_owner, counter_unit
         FROM django_app_account WHERE id = NEW.counter_account_id;
         IF NOT FOUND OR counter_owner <> NEW.owner_id THEN
           RETURN NEW;
         END IF;
         IF counter_unit <> acct_unit THEN
           RAISE EXCEPTION 'transfer counter account must share the account unit'
             USING ERRCODE = 'check_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER movement_same_unit_check BEFORE INSERT ON django_app_savingsmovement
       FOR EACH ROW EXECUTE FUNCTION ft_movement_same_unit()""",
]

POSTGRES_REVERSE = [
    "DROP TRIGGER movement_same_unit_check ON django_app_savingsmovement",
    "DROP FUNCTION ft_movement_same_unit()",
    "DROP TRIGGER holding_observation_unit_check ON django_app_holdingobservation",
    "DROP FUNCTION ft_holding_observation_unit()",
    "DROP TRIGGER balance_observation_unit_check ON django_app_balanceobservation",
    "DROP FUNCTION ft_balance_observation_unit()",
    "DROP TRIGGER account_unit_lock ON django_app_account",
    "DROP FUNCTION ft_account_unit_lock()",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0005_savings_movements"),
    ]

    operations = [
        migrations.AddField(
            model_name="account",
            name="unit",
            field=models.CharField(default="USD", editable=False, max_length=4),
            preserve_default=False,
        ),
        migrations.AddConstraint(
            model_name="account",
            constraint=models.CheckConstraint(
                condition=models.Q(("unit__in", ["TRY", "USD", "EUR", "gold"])),
                name="account_known_unit",
            ),
        ),
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
