"""TASK-032: monthly report schedule and the results of scheduled jobs with PostgreSQL integrity.

Reversing drops both tables with their rows; the reports stay.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


POSTGRES_FORWARD = [
    """ALTER TABLE django_app_joboccurrence
       ADD CONSTRAINT job_report_same_owner_and_period FOREIGN KEY (report_id, owner_id, period_start)
       REFERENCES django_app_monthlyreport (id, owner_id, period_start)""",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0016_monthly_reports"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ReportSchedule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("enabled", models.BooleanField(default=False)),
                ("month_day", models.PositiveSmallIntegerField()),
                ("at", models.TimeField()),
                ("active_from", models.DateTimeField(editable=False)),
                ("paused_at", models.DateTimeField(editable=False, null=True)),
                ("version", models.PositiveIntegerField(default=1, editable=False)),
                ("owner", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("month_day__gte", 1), ("month_day__lte", 28)), name="schedule_month_day_range"),
                    models.CheckConstraint(condition=models.Q(("version__gte", 1)), name="schedule_version_positive"),
                ],
            },
        ),
        migrations.CreateModel(
            name="JobOccurrence",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(editable=False, max_length=10)),
                ("period_start", models.DateField(editable=False)),
                ("due_at", models.DateTimeField(editable=False)),
                ("status", models.CharField(editable=False, max_length=10)),
                ("resolved_at", models.DateTimeField(editable=False)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("report", models.ForeignKey(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.monthlyreport")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("owner", "kind", "period_start"), name="job_once_per_period"),
                    models.CheckConstraint(condition=models.Q(models.Q(("report__isnull", False), ("status", "done")), models.Q(("report__isnull", True), ("status", "failed")), _connector="OR"), name="job_done_has_report"),
                ],
            },
        ),
        # Reversing drops the table, and its key with it.
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), migrations.RunPython.noop),
    ]
