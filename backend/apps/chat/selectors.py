from django.db.models import Prefetch

from apps.chat.models import ConversationMember, Message
from apps.users.models import Profile


def membership(conversation_id: int, profile: Profile) -> ConversationMember | None:
    return (
        ConversationMember.objects.select_related("conversation__application")
        .filter(conversation_id=conversation_id, profile=profile)
        .first()
    )


def memberships_of(profile: Profile):
    members = ConversationMember.objects.select_related("profile")
    return (
        ConversationMember.objects.filter(profile=profile)
        .select_related("conversation")
        .prefetch_related(Prefetch("conversation__members", queryset=members))
        .order_by("-conversation__last_message_at", "-conversation_id")
    )


def visible_messages(conversation_id: int):
    return Message.objects.filter(conversation_id=conversation_id, is_hidden=False).select_related("sender")


def message_for_member(message_id: int, profile: Profile) -> Message | None:
    return (
        Message.objects.filter(pk=message_id, is_hidden=False, conversation__members__profile=profile)
        .select_related("conversation")
        .first()
    )


def conversation_ids_for(profile_id: int) -> list:
    return list(
        ConversationMember.objects.filter(profile_id=profile_id).values_list("conversation_id", flat=True)
    )


def is_member(conversation_id: int, profile_id: int) -> bool:
    return ConversationMember.objects.filter(conversation_id=conversation_id, profile_id=profile_id).exists()
