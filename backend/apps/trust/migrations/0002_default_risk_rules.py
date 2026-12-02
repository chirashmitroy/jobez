from django.db import migrations

from apps.trust.defaults import DEFAULT_RULES, ensure_default_rules



def add_rules(apps, schema_editor):
    ensure_default_rules(apps.get_model("trust", "RiskRule"))


def remove_rules(apps, schema_editor):
    RiskRule = apps.get_model("trust", "RiskRule")
    for kind, pattern, _, _ in DEFAULT_RULES:
        RiskRule.objects.filter(kind=kind, pattern=pattern).delete()


class Migration(migrations.Migration):
    dependencies = [("trust", "0001_initial")]

    operations = [migrations.RunPython(add_rules, remove_rules)]
