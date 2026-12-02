from django.db import migrations

from apps.notifications.defaults import ensure_default_templates


def seed(apps, schema_editor):
    ensure_default_templates(apps.get_model("notifications", "NotificationTemplate"))


class Migration(migrations.Migration):
    dependencies = [("notifications", "0002_templates_deliveries_preferences")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
