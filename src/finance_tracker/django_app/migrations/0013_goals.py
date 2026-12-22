"""TASK-011: savings goals and their PostgreSQL integrity. Reversing drops the goals; accounts are untouched."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

# ft_append_only() comes from migration 0002.
POSTGRES_FORWARD = [
    """CREATE FUNCTION ft_goal_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF TG_OP = 'DELETE' THEN
           RAISE EXCEPTION '%% rows cannot be deleted', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         IF OLD.closed_at IS NOT NULL THEN
           RAISE EXCEPTION 'a closed goal cannot change' USING ERRCODE = 'restrict_violation';
         END IF;
         IF (NEW.id, NEW.owner_id, NEW.submission_key, NEW.fingerprint, NEW.created_at)
            IS DISTINCT FROM
            (OLD.id, OLD.owner_id, OLD.submission_key, OLD.fingerprint, OLD.created_at) THEN
           RAISE EXCEPTION 'goal owner, submission_key, fingerprint and created_at are immutable'
             USING ERRCODE = 'restrict_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER goal_immutable BEFORE UPDATE OR DELETE ON django_app_goal
       FOR EACH ROW EXECUTE FUNCTION ft_goal_immutable()""",
    """CREATE TRIGGER goal_no_truncate BEFORE TRUNCATE ON django_app_goal
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
]

POSTGRES_REVERSE = [
    "DROP TRIGGER goal_no_truncate ON django_app_goal",
    "DROP TRIGGER goal_immutable ON django_app_goal",
    "DROP FUNCTION ft_goal_immutable()",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0012_wealth_snapshots"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Goal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100)),
                ("target_minor", models.BigIntegerField()),
                ("target_date", models.DateField()),
                ("closed_at", models.DateTimeField(blank=True, editable=False, null=True)),
                ("version", models.PositiveIntegerField(default=1, editable=False)),
                ("created_at", models.DateTimeField(editable=False)),
                ("submission_key", models.UUIDField(editable=False)),
                ("fingerprint", models.CharField(editable=False, max_length=64)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(fields=("owner", "submission_key"), name="goal_owner_submission_key"),
                    models.UniqueConstraint(fields=("id", "owner"), name="goal_id_owner"),
                    models.CheckConstraint(condition=models.Q(("target_minor__gte", 1), ("target_minor__lte", 9223372036854775807)), name="goal_target_range"),
                    models.CheckConstraint(condition=models.Q(("version__gte", 1)), name="goal_version_positive"),
                ],
            },
        ),
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
