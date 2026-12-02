from django.db import migrations

WORKEZ_LLM_PROCESSOR = {
    "name": "Work-Ez assistant language model provider",
    "purpose": "Plugin building and assistant answers inside Work-Ez workspaces",
    "data_shared": "Anonymised workspace setup and owner instructions; no customer records",
    "location": "As stated in the Work-Ez data processing terms",
}


def add_processor(apps, schema_editor):
    processor = apps.get_model("privacy", "Processor")
    processor.objects.get_or_create(name=WORKEZ_LLM_PROCESSOR["name"], defaults=WORKEZ_LLM_PROCESSOR)


def remove_processor(apps, schema_editor):
    apps.get_model("privacy", "Processor").objects.filter(name=WORKEZ_LLM_PROCESSOR["name"]).delete()


class Migration(migrations.Migration):
    dependencies = [("privacy", "0002_defaults")]

    operations = [migrations.RunPython(add_processor, remove_processor)]
