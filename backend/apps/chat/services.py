import re
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.chat.models import Conversation, ConversationMember, Message, ReplyTiming
from apps.chat.scan_tasks import scan_message_attachment
from apps.core.exceptions import RuleBroken
from apps.core.realtime import push_to_group
from apps.interactions.models import Application
from apps.notifications.services import user_group
from apps.ranking.services.stats import set_reply_minutes
from apps.trust.services.ramp import check_and_count, ensure_not_restricted, record_message_velocity
from apps.trust.services.risk import assess_content, attach_object
from apps.users.models import Profile

MAX_GROUP_MEMBERS = 50
REPLY_SAMPLE = 20
LINK_PATTERN = re.compile(r"https?://|www\.", re.IGNORECASE)
BLOCKED_MESSAGE = (
    "This message was not sent because it looks unsafe. Never ask for payments or OTPs outside agreed terms."
)


def conversation_group(conversation_id: int) -> str:
    return f"conversation.{conversation_id}"


def direct_key_for(first_id: int, second_id: int) -> str:
    low, high = sorted([first_id, second_id])
    return f"{low}:{high}"


def create_direct(application: Application, opener: Profile, key: str) -> Conversation:
    ensure_not_restricted(opener)
    check_and_count(opener, "new_conversation")
    with transaction.atomic():
        conversation = Conversation.objects.create(
            kind=Conversation.Kind.DIRECT, created_by=opener, direct_key=key, application=application
        )
        ConversationMember.objects.bulk_create(
            [
                ConversationMember(conversation=conversation, profile_id=application.applicant_id),
                ConversationMember(conversation=conversation, profile_id=application.project.owner_id),
            ]
        )
    return conversation


def open_direct_chat(application: Application, opener: Profile) -> tuple[Conversation, bool]:
    key = direct_key_for(application.applicant_id, application.project.owner_id)
    existing = Conversation.objects.filter(direct_key=key).first()
    if existing is not None:
        return existing, False
    try:
        return create_direct(application, opener, key), True
    except IntegrityError:
        return Conversation.objects.get(direct_key=key), False


def create_group(creator: Profile, name: str, member_ids: list) -> Conversation:
    member_ids = sorted(set(member_ids) - {creator.pk})
    if not member_ids or len(member_ids) + 1 > MAX_GROUP_MEMBERS:
        raise RuleBroken(f"Groups need 2 to {MAX_GROUP_MEMBERS} members.")
    keys = [direct_key_for(creator.pk, member_id) for member_id in member_ids]
    if Conversation.objects.filter(direct_key__in=keys).count() != len(member_ids):
        raise RuleBroken("You can only add people you already chat with.")
    ensure_not_restricted(creator)
    check_and_count(creator, "new_conversation")
    with transaction.atomic():
        conversation = Conversation.objects.create(
            kind=Conversation.Kind.GROUP, name=name, created_by=creator
        )
        members = [ConversationMember(conversation=conversation, profile=creator, is_admin=True)]
        members += [
            ConversationMember(conversation=conversation, profile_id=member_id) for member_id in member_ids
        ]
        ConversationMember.objects.bulk_create(members)
    return conversation


def accepted_between_parties(conversation: Conversation) -> bool:
    application = conversation.application
    return application is not None and application.status == Application.Status.ACCEPTED


def check_message_limits(sender: Profile, conversation: Conversation, body: str, attachment) -> None:
    if not body and not attachment:
        raise RuleBroken("Write a message or attach a file.")
    if LINK_PATTERN.search(body):
        check_and_count(sender, "message_with_link")
    if attachment:
        check_and_count(sender, "attachment")
    record_message_velocity(sender, conversation.pk)


def store_blocked(conversation: Conversation, sender: Profile, body: str, assessment) -> None:
    message = Message.objects.create(
        conversation=conversation,
        sender=sender,
        body=body,
        risk_decision=Message.RiskDecision.BLOCK,
        is_hidden=True,
    )
    attach_object(assessment, message.pk)


def send_message(conversation: Conversation, sender: Profile, body: str, attachment=None) -> Message:
    check_message_limits(sender, conversation, body, attachment)
    extra = {"accepted": accepted_between_parties(conversation)}
    result = assess_content(sender, "MESSAGE", None, body, extra)
    if result.decision == "BLOCK":
        store_blocked(conversation, sender, body, result.assessment)
        raise RuleBroken(BLOCKED_MESSAGE)
    with transaction.atomic():
        message = Message.objects.create(
            conversation=conversation,
            sender=sender,
            body=body,
            attachment=attachment or "",
            attachment_name=(attachment.name[:150] if attachment else ""),
            risk_decision=result.decision,
        )
        attach_object(result.assessment, message.pk)
        conversation_updates = {"last_message_at": message.created_at}
        if result.decision == "WARN":
            conversation_updates["safety_warning"] = True
        Conversation.objects.filter(pk=conversation.pk).update(**conversation_updates)
        ConversationMember.objects.filter(conversation=conversation).exclude(profile=sender).update(
            unread_count=F("unread_count") + 1
        )
        transaction.on_commit(lambda: after_send(message))
        if attachment:
            transaction.on_commit(lambda: scan_message_attachment.delay(message.pk))
    return message


def message_payload(message: Message) -> dict:
    return {
        "id": message.pk,
        "conversation_id": message.conversation_id,
        "sender_id": message.sender_id,
        "body": message.body,
        "has_attachment": bool(message.attachment),
        "attachment_name": message.attachment_name,
        "risk_decision": message.risk_decision,
        "created_at": message.created_at.isoformat(),
    }


def after_send(message: Message) -> None:
    push_to_group(conversation_group(message.conversation_id), "message", message_payload(message))
    members = ConversationMember.objects.filter(conversation_id=message.conversation_id).exclude(
        profile_id=message.sender_id
    )
    for member in members:
        payload = {"conversation_id": message.conversation_id, "unread_count": member.unread_count}
        push_to_group(user_group(member.profile_id), "conversation", payload)
    record_reply_timing(message)


def record_reply_timing(message: Message) -> None:
    if ReplyTiming.objects.filter(
        profile_id=message.sender_id, conversation_id=message.conversation_id
    ).exists():
        return
    first_received = (
        Message.objects.filter(conversation_id=message.conversation_id, created_at__lt=message.created_at)
        .exclude(sender_id=message.sender_id)
        .order_by("created_at")
        .first()
    )
    if first_received is None:
        return
    minutes = (message.created_at - first_received.created_at).total_seconds() / 60
    try:
        ReplyTiming.objects.create(
            profile_id=message.sender_id, conversation_id=message.conversation_id, minutes=minutes
        )
    except IntegrityError:
        return
    recent = ReplyTiming.objects.filter(profile_id=message.sender_id).order_by("-created_at")[:REPLY_SAMPLE]
    set_reply_minutes(message.sender_id, [timing.minutes for timing in recent])


def mark_conversation_read(conversation: Conversation, profile: Profile) -> None:
    ConversationMember.objects.filter(conversation=conversation, profile=profile).update(
        unread_count=0, last_read_at=timezone.now()
    )


def set_message_visibility(message_id: int, visible: bool) -> None:
    Message.objects.filter(pk=message_id).update(is_hidden=not visible)


def hide_messages_of(profile_id: int) -> int:
    return Message.objects.filter(sender_id=profile_id).update(is_hidden=True)


def recent_chat_contacts(profile_id: int, days: int = 90):
    since = timezone.now() - timedelta(days=days)
    conversation_ids = ConversationMember.objects.filter(
        profile_id=profile_id, conversation__last_message_at__gte=since
    ).values("conversation_id")
    contact_ids = ConversationMember.objects.filter(conversation_id__in=conversation_ids).exclude(
        profile_id=profile_id
    )
    return Profile.objects.filter(pk__in=contact_ids.values("profile_id"))
