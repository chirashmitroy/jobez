from django.conf import settings
from rest_framework import serializers

from apps.chat.models import ConversationMember, Message
from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.core.validators import ATTACHMENT_TYPES, validate_upload

MAX_MEMBER_IDS = 49


class MessageCreateSerializer(CleanSerializer):
    body = serializers.CharField(max_length=5000, allow_blank=True, required=False, default="")
    attachment = serializers.FileField(required=False)

    def validate_attachment(self, value):
        validate_upload(value, ATTACHMENT_TYPES)
        return value


class MessageSerializer(CleanModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    has_attachment = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id",
            "conversation",
            "sender",
            "sender_name",
            "body",
            "has_attachment",
            "attachment_name",
            "risk_decision",
            "created_at",
        ]
        read_only_fields = fields

    def get_has_attachment(self, message):
        return bool(message.attachment)


class GroupCreateSerializer(CleanSerializer):
    name = serializers.CharField(max_length=80)
    member_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), max_length=MAX_MEMBER_IDS)


class ConversationItemSerializer(CleanModelSerializer):
    conversation_id = serializers.IntegerField(source="conversation.id", read_only=True)
    kind = serializers.CharField(source="conversation.kind", read_only=True)
    name = serializers.SerializerMethodField()
    member_names = serializers.SerializerMethodField()
    last_message_at = serializers.DateTimeField(source="conversation.last_message_at", read_only=True)
    application_id = serializers.IntegerField(source="conversation.application_id", read_only=True)
    safety_warning = serializers.SerializerMethodField()

    class Meta:
        model = ConversationMember
        fields = [
            "conversation_id",
            "kind",
            "name",
            "member_names",
            "unread_count",
            "last_message_at",
            "application_id",
            "safety_warning",
        ]
        read_only_fields = fields

    def other_members(self, member):
        return [other for other in member.conversation.members.all() if other.profile_id != member.profile_id]

    def get_name(self, member):
        if member.conversation.name:
            return member.conversation.name
        others = self.other_members(member)
        return others[0].profile.full_name if others else ""

    def get_member_names(self, member):
        return [other.profile.full_name for other in self.other_members(member)]

    def get_safety_warning(self, member):
        return settings.CHAT_SAFETY_WARNING if member.conversation.safety_warning else None
