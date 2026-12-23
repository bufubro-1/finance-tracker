"""TASK-030: optional income and expense estimates. Reversing drops them; accounts and goals are untouched."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0014_goal_account_links"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FinancialProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("income_minor", models.BigIntegerField(blank=True, null=True)),
                ("expenses_minor", models.BigIntegerField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(editable=False)),
                ("reviewed_at", models.DateTimeField(editable=False)),
                ("version", models.PositiveIntegerField(default=1, editable=False)),
                ("owner", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("income_minor__gte", 0), ("income_minor__lte", 9223372036854775807)), name="profile_income_range"),
                    models.CheckConstraint(condition=models.Q(("expenses_minor__gte", 0), ("expenses_minor__lte", 9223372036854775807)), name="profile_expenses_range"),
                    models.CheckConstraint(condition=models.Q(("version__gte", 1)), name="profile_version_positive"),
                ],
            },
        ),
    ]
