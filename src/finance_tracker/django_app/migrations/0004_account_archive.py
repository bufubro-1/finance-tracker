"""TASK-004B: account archive timestamp."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0003_assets_and_holdings"),
    ]

    operations = [
        migrations.AddField(
            model_name="account",
            name="archived_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
    ]
