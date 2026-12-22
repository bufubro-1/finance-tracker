"""TASK-043: in-app notifications table, indexes and PostgreSQL integrity."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

# ft_append_only() comes from migration 0002.
POSTGRES_FORWARD = [
    """ALTER TABLE django_app_notification
       ADD CONSTRAINT notification_occurrence_same_owner FOREIGN KEY (occurrence_id, owner_id)
       REFERENCES django_app_recurringoccurrence (id, owner_id)""",
    """CREATE FUNCTION ft_notification_insert() RETURNS trigger LANGUAGE plpgsql AS $$
       DECLARE
         o_owner bigint;
         o_status varchar(8);
       BEGIN
         IF NEW.kind NOT IN ('recurring_posted', 'recurring_failed') THEN
           RETURN NEW;
         END IF;
         SELECT owner_id, status INTO o_owner, o_status
         FROM django_app_recurringoccurrence WHERE id = NEW.occurrence_id;
         IF NOT FOUND OR o_owner <> NEW.owner_id THEN
           RETURN NEW;
         END IF;
         IF NOT ((NEW.kind = 'recurring_posted' AND o_status = 'posted')
                 OR (NEW.kind = 'recurring_failed' AND o_status = 'failed')) THEN
           RAISE EXCEPTION 'notification kind must match occurrence status'
             USING ERRCODE = 'check_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER notification_insert_check BEFORE INSERT ON django_app_notification
       FOR EACH ROW EXECUTE FUNCTION ft_notification_insert()""",
    """CREATE FUNCTION ft_notification_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
       BEGIN
         IF TG_OP = 'DELETE' THEN
           RAISE EXCEPTION '%% rows are append-only', TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         IF (NEW.id, NEW.owner_id, NEW.kind, NEW.occurrence_id, NEW.created_at)
            IS DISTINCT FROM
            (OLD.id, OLD.owner_id, OLD.kind, OLD.occurrence_id, OLD.created_at)
            OR OLD.read_at IS NOT NULL OR NEW.read_at IS NULL THEN
           RAISE EXCEPTION '%% rows are append-only except setting read_at once',
             TG_TABLE_NAME USING ERRCODE = 'restrict_violation';
         END IF;
         RETURN NEW;
       END $$""",
    """CREATE TRIGGER notification_append_only BEFORE UPDATE OR DELETE ON django_app_notification
       FOR EACH ROW EXECUTE FUNCTION ft_notification_append_only()""",
    """CREATE TRIGGER notification_no_truncate BEFORE TRUNCATE ON django_app_notification
       FOR EACH STATEMENT EXECUTE FUNCTION ft_append_only()""",
]

POSTGRES_REVERSE = [
    "DROP TRIGGER notification_no_truncate ON django_app_notification",
    "DROP TRIGGER notification_append_only ON django_app_notification",
    "DROP FUNCTION ft_notification_append_only()",
    "DROP TRIGGER notification_insert_check ON django_app_notification",
    "DROP FUNCTION ft_notification_insert()",
    "ALTER TABLE django_app_notification DROP CONSTRAINT notification_occurrence_same_owner",
]


def postgres_only(statements):
    def run(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            for statement in statements:
                schema_editor.execute(statement)
    return run


class Migration(migrations.Migration):

    dependencies = [
        ("django_app", "0008_recurring_flows"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Notification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(editable=False, max_length=24)),
                ("created_at", models.DateTimeField(editable=False)),
                ("read_at", models.DateTimeField(blank=True, editable=False, null=True)),
                ("occurrence", models.OneToOneField(editable=False, on_delete=django.db.models.deletion.PROTECT, related_name="notification", to="django_app.recurringoccurrence")),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("kind__in", ["recurring_posted", "recurring_failed"])),
                        name="notification_known_kind",
                    ),
                ],
                "indexes": [
                    models.Index(
                        condition=models.Q(("read_at__isnull", True)),
                        fields=["owner", "id"],
                        name="notification_owner_unread_idx",
                    ),
                    models.Index(
                        fields=["owner", "-id"],
                        name="notification_owner_newest_idx",
                    ),
                ],
            },
        ),
        migrations.RunPython(postgres_only(POSTGRES_FORWARD), postgres_only(POSTGRES_REVERSE)),
    ]
