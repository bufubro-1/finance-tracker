"""TASK-033: reminder emails as a second kind of scheduled job.

Reversing deletes the reminder rows, so a reminder that is still due would be sent again after a new migration; reports
and their jobs stay.
"""

from django.db import migrations, models


def delete_reminders(apps, schema_editor):
    apps.get_model("django_app", "JobOccurrence").objects.using(schema_editor.connection.alias).filter(kind="reminder").delete()


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0017_report_schedule"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="joboccurrence", name="job_done_has_report"),
        migrations.AddField(
            model_name="joboccurrence", name="attempts",
            field=models.PositiveSmallIntegerField(default=0, editable=False),
        ),
        migrations.AddField(
            model_name="joboccurrence", name="claimed_at", field=models.DateTimeField(editable=False, null=True),
        ),
        migrations.AlterField(
            model_name="joboccurrence", name="resolved_at", field=models.DateTimeField(editable=False, null=True),
        ),
        migrations.AddConstraint(
            model_name="joboccurrence",
            constraint=models.CheckConstraint(
                condition=models.Q(kind="report", attempts=0, claimed_at__isnull=True) & (
                    models.Q(status="done", report__isnull=False) | models.Q(status="failed", report__isnull=True)
                )
                | models.Q(kind="reminder", attempts__gte=1, attempts__lte=3, claimed_at__isnull=False, report__isnull=True,
                           status__in=["sending", "sent", "failed", "uncertain"]),
                name="job_done_has_report",
            ),
        ),
        migrations.AddConstraint(
            model_name="joboccurrence",
            constraint=models.CheckConstraint(
                condition=models.Q(status="sending", resolved_at__isnull=True)
                | (~models.Q(status="sending") & models.Q(resolved_at__isnull=False)),
                name="job_resolved_unless_sending",
            ),
        ),
        # Last, so that a reversal runs it first: the old constraints refuse reminder rows.
        migrations.RunPython(migrations.RunPython.noop, delete_reminders),
    ]
