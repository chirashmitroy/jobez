from django.db import transaction

from apps.interactions.tasks import apply_application_moderation, cascade_ban_to_applications


def on_profile_banned(sender, profile, **kwargs):
    transaction.on_commit(lambda: cascade_ban_to_applications.delay(profile.pk))


def on_content_moderated(sender, content_type, object_id, visible, **kwargs):
    if content_type == "APPLICATION":
        transaction.on_commit(lambda: apply_application_moderation.delay(object_id, visible))
