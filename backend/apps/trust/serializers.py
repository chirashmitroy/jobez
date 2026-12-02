from rest_framework import serializers

from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.trust.models import Appeal, ContentType, Flag, Report, RiskAssessment, Strike
from apps.users.models import Profile


class ReportCreateSerializer(CleanSerializer):
    target_profile_id = serializers.PrimaryKeyRelatedField(
        queryset=Profile.objects.filter(account__is_active=True), source="target_profile"
    )
    content_type = serializers.ChoiceField(choices=ContentType.choices)
    object_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    reason = serializers.ChoiceField(choices=Report.Reason.choices)
    details = serializers.CharField(max_length=5000, allow_blank=True, required=False, default="")


class ReportSerializer(CleanModelSerializer):
    class Meta:
        model = Report
        fields = [
            "id",
            "reporter",
            "target_profile",
            "content_type",
            "object_id",
            "reason",
            "details",
            "status",
            "priority",
            "created_at",
        ]
        read_only_fields = fields


class StrikeSerializer(CleanModelSerializer):
    appeal_status = serializers.CharField(source="appeal.status", read_only=True, default=None)

    class Meta:
        model = Strike
        fields = ["id", "level", "reason", "expires_at", "is_active", "created_at", "appeal_status"]
        read_only_fields = fields


class AppealCreateSerializer(CleanSerializer):
    text = serializers.CharField(max_length=5000)


class AppealSerializer(CleanModelSerializer):
    class Meta:
        model = Appeal
        fields = ["id", "strike", "text", "status", "decided_at"]
        read_only_fields = fields


class RiskAssessmentSerializer(CleanModelSerializer):
    class Meta:
        model = RiskAssessment
        fields = ["id", "content_type", "object_id", "author", "score", "decision", "reasons", "created_at"]
        read_only_fields = fields


class FlagSerializer(CleanModelSerializer):
    class Meta:
        model = Flag
        fields = ["id", "profile", "kind", "details", "status", "created_at"]
        read_only_fields = fields


class QueueDecisionSerializer(CleanSerializer):
    action = serializers.ChoiceField(choices=["dismiss", "allow", "hide", "strike"])
    reason = serializers.CharField(max_length=2000, allow_blank=True, required=False, default="")


class AppealDecisionSerializer(CleanSerializer):
    overturn = serializers.BooleanField()
