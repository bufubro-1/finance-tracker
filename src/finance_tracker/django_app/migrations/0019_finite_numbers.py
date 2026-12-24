"""TASK-019: PostgreSQL refuses NaN in every exact number and negative numbers in snapshot lines (TC-043, NFR-008).

For numeric, NaN is greater than every number, so the older range checks accept it. A NULL (unknown) still passes, as it
does every check. The precision of the columns refuses infinity. SQLite stores these columns as text and has no NaN.
Reversing drops the checks and changes no row.
"""

from django.db import migrations

CHECKS = [
    ("holdingobservation", "holding_quantity_finite", "quantity <> 'NaN'"),
    ("priceobservation", "price_unit_price_finite", "unit_price <> 'NaN'"),
    ("savingsmovement", "movement_amount_finite", "amount <> 'NaN'"),
    ("recurringflow", "recurring_flow_amount_finite", "amount <> 'NaN'"),
    ("recurringoccurrence", "recurring_occurrence_amount_finite", "amount <> 'NaN'"),
    ("snapshotline", "snapshotline_quantity_finite", "quantity >= 0 AND quantity <> 'NaN'"),
    ("snapshotline", "snapshotline_unit_price_finite", "unit_price >= 0 AND unit_price <> 'NaN'"),
]
POSTGRES_FORWARD = [f"ALTER TABLE django_app_{table} ADD CONSTRAINT {name} CHECK ({check})" for table, name, check in CHECKS]
POSTGRES_REVERSE = [f"ALTER TABLE django_app_{table} DROP CONSTRAINT {name}" for table, name, _ in CHECKS]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0018_reminder_delivery"),
    ]

    operations = [
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
