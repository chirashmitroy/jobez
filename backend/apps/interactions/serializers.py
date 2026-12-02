from rest_framework import serializers

from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.interactions.models import Application, Review
from apps.users.models import Profile


class ApplySerializer(CleanSerializer):
    cover_note = serializers.CharField(max_length=5000)
    quoted_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    timeline_days = serializers.IntegerField(min_value=1, max_value=3650, required=False, allow_null=True)


class MyApplicationSerializer(CleanModelSerializer):
    project_title = serializers.CharField(source="project.title", read_only=True)

    class Meta:
        model = Application
        fields = [
            "id",
            "project",
            "project_title",
            "status",
            "cover_note",
            "quoted_amount",
            "timeline_days",
            "outcome",
            "payment_status_note",
            "created_at",
        ]
        read_only_fields = fields


class DecisionSerializer(CleanSerializer):
    status = serializers.ChoiceField(choices=["SHORTLISTED", "ACCEPTED", "REJECTED"])


class OutcomeSerializer(CleanSerializer):
    application_id = serializers.IntegerField(min_value=1)
    outcome = serializers.ChoiceField(choices=["COMPLETED", "ABANDONED", "CANCELLED_AFTER_ACCEPT"])
    delivered_on_time = serializers.BooleanField(required=False, allow_null=True, default=None)


class CompleteSerializer(CleanSerializer):
    outcomes = OutcomeSerializer(many=True)


class ReviewCreateSerializer(CleanSerializer):
    reviewee_id = serializers.PrimaryKeyRelatedField(queryset=Profile.objects.all(), source="reviewee")
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=2000, allow_blank=True, required=False, default="")


class ReviewSerializer(CleanModelSerializer):
    reviewer_name = serializers.CharField(source="reviewer.full_name", read_only=True)
    project_title = serializers.CharField(source="project.title", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "project",
            "project_title",
            "reviewer",
            "reviewer_name",
            "rating",
            "comment",
            "created_at",
        ]
        read_only_fields = fields


class PaymentNoteSerializer(CleanSerializer):
    note = serializers.CharField(max_length=500)
