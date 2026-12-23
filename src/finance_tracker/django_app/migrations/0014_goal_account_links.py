"""TASK-029: accounts linked to a goal and their PostgreSQL integrity. Reversing drops the links only."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

# ft_append_only() comes from migration 0002.
POSTGRES_FORWARD = [
    """ALTER TABLE django_app_goalaccountlink
       ADD CONSTRAINT goal_link_goal_same_owner FOREIGN KEY (goal_id, owner_id)
       REFERENCES django_app_goal (id, owner_id)""",
    """ALTER TABLE django_app_goalaccountlink
       ADD CONSTRAINT goal_link_account_same_owner FOREIGN KEY (account_id, owner_id)
       REFERENCES django_app_account (id, owner_id)""",
    """CREATE FUNCTION ft_goal_link_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF TG_OP = 'DELETE' THEN
           RAISE EXCEPTION '%% rows are append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         IF (NEW.id, NEW.owner_id, NEW.goal_id, NEW.account_id, NEW.created_at)
            IS DISTINCT FROM
            (OLD.id, OLD.owner_id, OLD.goal_id, OLD.account_id, OLD.created_at)
            OR OLD.released_at IS NOT NULL OR NEW.released_at IS NULL THEN
           RAISE EXCEPTION '%% rows are append-only except setting released_at once',
             TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER goal_link_append_only BEFORE UPDATE OR DELETE ON django_app_goalaccountlink
       FOR EACH ROW EXECUTE FUNCTION ft_goal_link_append_only()""",
    """CREATE TRIGGER goal_link_no_truncate BEFORE TRUNCATE ON django_app_goalaccountlink
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
]

POSTGRES_REVERSE = [
    "DROP TRIGGER goal_link_no_truncate ON django_app_goalaccountlink",
    "DROP TRIGGER goal_link_append_only ON django_app_goalaccountlink",
    "DROP FUNCTION ft_goal_link_append_only()",
    "ALTER TABLE django_app_goalaccountlink DROP CONSTRAINT goal_link_account_same_owner",
    "ALTER TABLE django_app_goalaccountlink DROP CONSTRAINT goal_link_goal_same_owner",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0013_goals"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="GoalAccountLink",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(editable=False)),
                ("released_at", models.DateTimeField(blank=True, editable=False, null=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.account")),
                ("goal", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to="django_app.goal")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(condition=models.Q(("released_at__isnull", True)), fields=("account",), name="goal_link_one_active_per_account"),
                ],
            },
        ),
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
