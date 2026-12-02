from django.db import transaction

from apps.market.tasks import apply_project_moderation, hide_banned_projects


def on_profile_banned(sender, profile, **kwargs):
    transaction.on_commit(lambda: hide_banned_projects.delay(profile.pk))


def on_content_moderated(sender, content_type, object_id, visible, **kwargs):
    if content_type == "PROJECT":
        transaction.on_commit(lambda: apply_project_moderation.delay(object_id, visible))
