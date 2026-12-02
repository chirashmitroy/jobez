from rest_framework import serializers

from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.notifications.defaults import MANDATORY_CATEGORIES
from apps.notifications.models import Category, Notification, NotificationPreference


class NotificationSerializer(CleanModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "category", "title", "body", "data", "is_read", "read_at", "created_at"]
        read_only_fields = fields


class MarkReadSerializer(CleanSerializer):
    ids = serializers.ListField(child=serializers.IntegerField(min_value=1), max_length=500, required=False)


class PreferenceSerializer(CleanModelSerializer):
    mandatory = serializers.SerializerMethodField()

    class Meta:
        model = NotificationPreference
        fields = ["category", "in_app", "realtime", "sms", "mandatory"]
        read_only_fields = ["category", "in_app", "mandatory"]

    def get_mandatory(self, preference):
        return preference.category in MANDATORY_CATEGORIES


class PreferenceUpdateSerializer(CleanSerializer):
    category = serializers.ChoiceField(choices=Category.choices)
    realtime = serializers.BooleanField(required=False)
    sms = serializers.BooleanField(required=False)

    def validate_category(self, value):
        if value in MANDATORY_CATEGORIES:
            raise serializers.ValidationError("This category cannot be muted.")
        return value


class SmsReportSerializer(CleanSerializer):
    message_id = serializers.CharField(max_length=80)
    status = serializers.ChoiceField(choices=["delivered", "failed"])
