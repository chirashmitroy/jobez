from django.db import transaction

from apps.chat.tasks import apply_message_moderation, cascade_ban_to_chat


def on_profile_banned(sender, profile, **kwargs):
    transaction.on_commit(lambda: cascade_ban_to_chat.delay(profile.pk))


def on_content_moderated(sender, content_type, object_id, visible, **kwargs):
    if content_type == "MESSAGE":
        transaction.on_commit(lambda: apply_message_moderation.delay(object_id, visible))
