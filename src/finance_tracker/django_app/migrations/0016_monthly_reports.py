"""TASK-031: immutable monthly reports with PostgreSQL integrity.

Reversing drops the table with its rows; the records the reports were made from stay.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


# ft_append_only() comes from migration 0002.
POSTGRES_FORWARD = [
    """ALTER TABLE django_app_monthlyreport
       ADD CONSTRAINT report_supersedes_same_chain FOREIGN KEY (supersedes_id, owner_id, period_start)
       REFERENCES django_app_monthlyreport (id, owner_id, period_start)""",
    """ALTER TABLE django_app_monthlyreport
       ADD CONSTRAINT report_snapshot_same_owner_and_day FOREIGN KEY (wealth_snapshot_id, owner_id, period_end)
       REFERENCES django_app_wealthsnapshot (id, owner_id, as_of_date)""",
    """CREATE TRIGGER report_append_only BEFORE UPDATE OR DELETE ON django_app_monthlyreport
       FOR EACH ROW EXECUTE FUNCTION ft_append_only()""",
    """CREATE TRIGGER report_no_truncate BEFORE TRUNCATE ON django_app_monthlyreport
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0015_financial_profile"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MonthlyReport",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("period_start", models.DateField(editable=False)),
                ("period_end", models.DateField(editable=False)),
                ("generated_at", models.DateTimeField(editable=False)),
                ("currency", models.CharField(editable=False, max_length=3)),
                ("minor_unit_scale", models.PositiveSmallIntegerField(editable=False)),
                ("calculation_version", models.PositiveSmallIntegerField(editable=False)),
                ("payload", models.JSONField(editable=False)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
                ("supersedes", models.OneToOneField(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="successor", to="django_app.monthlyreport")),
                ("wealth_snapshot", models.ForeignKey(editable=False, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.wealthsnapshot")),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(condition=models.Q(("supersedes__isnull", True)), fields=("owner", "period_start"), name="report_one_root_per_period"),
                    models.UniqueConstraint(fields=("id", "owner", "period_start"), name="report_chain_key"),
                    models.CheckConstraint(condition=models.Q(("supersedes__isnull", True), ("supersedes__lt", models.F("id")), _connector="OR"), name="report_supersedes_older"),
                    models.CheckConstraint(condition=models.Q(("period_end__gt", models.F("period_start"))), name="report_period_order"),
                ],
            },
        ),
        # Reversing drops the table, and its keys and triggers with it.
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), migrations.RunPython.noop),
    ]
