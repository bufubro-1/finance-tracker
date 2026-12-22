"""TASK-010 part a: price source and the owner's last price rounds (FR-055, DEC-052).

Existing prices stay untouched: the database default marks them manual. Reversing drops only the marks,
so after reversing and reapplying every fetched price is shown as "Elle" (manual).
"""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0010_price_observations"),
    ]

    operations = [
        migrations.AddField(
            model_name="priceobservation",
            name="source",
            field=models.CharField(db_default="manual", default="manual", editable=False, max_length=6),
        ),
        migrations.AddField(
            model_name="usersettings",
            name="prices_checked_at",
            field=models.DateTimeField(editable=False, null=True),
        ),
        migrations.AddField(
            model_name="usersettings",
            name="prices_succeeded_at",
            field=models.DateTimeField(editable=False, null=True),
        ),
        migrations.AddConstraint(
            model_name="priceobservation",
            constraint=models.CheckConstraint(
                condition=models.Q(("source__in", ["manual", "api"])), name="price_known_source",
            ),
        ),
    ]
