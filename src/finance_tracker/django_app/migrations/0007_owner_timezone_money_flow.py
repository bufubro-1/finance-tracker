"""TASK-041: owner timezone on UserSettings (DEC-047)."""

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0006_single_unit_accounts"),
    ]

    operations = [
        migrations.AddField(
            model_name="usersettings",
            name="timezone",
            field=models.CharField(db_default="Europe/Istanbul", default="Europe/Istanbul", max_length=64),
        ),
    ]
