from django.db import migrations

from apps.ranking.defaults import DEFAULT_PARAMS, DEFAULT_WEIGHTS


def create_global_config(apps, schema_editor):
    RankingConfig = apps.get_model("ranking", "RankingConfig")
    if not RankingConfig.objects.filter(project_type__isnull=True, is_active=True).exists():
        RankingConfig.objects.create(version=1, weights=DEFAULT_WEIGHTS, params=DEFAULT_PARAMS, is_active=True)


def remove_global_config(apps, schema_editor):
    apps.get_model("ranking", "RankingConfig").objects.filter(project_type__isnull=True, version=1).delete()


class Migration(migrations.Migration):
    dependencies = [("ranking", "0001_initial")]

    operations = [migrations.RunPython(create_global_config, remove_global_config)]
