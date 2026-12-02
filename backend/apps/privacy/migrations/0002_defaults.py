from django.conf import settings
from django.db import migrations

from apps.privacy.defaults import ensure_privacy_defaults


def seed(apps, schema_editor):
    ensure_privacy_defaults(
        apps.get_model("privacy", "PrivacyNotice"), apps.get_model("privacy", "RetentionRule"), settings.PRIVACY_NOTICE_URL
    )


class Migration(migrations.Migration):
    dependencies = [("privacy", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
