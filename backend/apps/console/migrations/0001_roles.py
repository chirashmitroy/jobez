from django.db import migrations

ROLES = [
    "SUPERADMIN",
    "MODERATOR",
    "VERIFIER",
    "FINANCE",
    "INVESTIGATOR",
    "CLAIMS_APPROVER",
    "PRIVACY_OFFICER",
    "CYBERCELL",
    "SUPPORT",
]


def create_roles(apps, schema_editor):
    group_model = apps.get_model("auth", "Group")
    for role in ROLES:
        group_model.objects.get_or_create(name=role)


class Migration(migrations.Migration):
    dependencies = [("auth", "0012_alter_user_first_name_max_length")]

    operations = [migrations.RunPython(create_roles, migrations.RunPython.noop)]
