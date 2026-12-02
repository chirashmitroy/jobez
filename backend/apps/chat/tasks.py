from celery import shared_task

from apps.chat.services import hide_messages_of, recent_chat_contacts, set_message_visibility
from apps.trust.services.moderation import warn_contacts_of_banned
from apps.users.models import Profile


@shared_task(queue="trust")
def cascade_ban_to_chat(profile_id):
    hide_messages_of(profile_id)
    banned = Profile.objects.filter(pk=profile_id).first()
    if banned is None:
        return 0
    return warn_contacts_of_banned(banned, recent_chat_contacts(profile_id))


@shared_task(queue="trust")
def apply_message_moderation(message_id, visible):
    set_message_visibility(message_id, visible)
