from rest_framework import serializers

from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.privacy.models import DataRequest, Nominee, Purpose

USER_KINDS = [
    DataRequest.Kind.ACCESS,
    DataRequest.Kind.CORRECTION,
    DataRequest.Kind.ERASURE,
    DataRequest.Kind.GRIEVANCE,
]


class ConsentSerializer(CleanSerializer):
    notice_version = serializers.CharField(max_length=20)
    age_confirmed = serializers.BooleanField()
    purposes = serializers.ListField(child=serializers.ChoiceField(choices=Purpose.choices), max_length=10)


class ConsentChangeSerializer(CleanSerializer):
    consents = serializers.DictField(child=serializers.BooleanField())

    def validate_consents(self, value):
        unknown = set(value) - set(Purpose.values)
        if unknown:
            raise serializers.ValidationError("Unknown purpose.")
        return value


class DataRequestCreateSerializer(CleanSerializer):
    kind = serializers.ChoiceField(choices=USER_KINDS)
    details = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")

    def validate(self, attrs):
        needs_text = (DataRequest.Kind.CORRECTION, DataRequest.Kind.GRIEVANCE)
        if attrs["kind"] in needs_text and len(attrs["details"].strip()) < 10:
            raise serializers.ValidationError("Describe your request in a few words.")
        return attrs


class DataRequestSerializer(CleanModelSerializer):
    download_ready = serializers.SerializerMethodField()

    class Meta:
        model = DataRequest
        fields = [
            "id",
            "kind",
            "status",
            "details",
            "due_at",
            "grace_ends_at",
            "resolution",
            "result_expires_at",
            "download_ready",
            "created_at",
        ]
        read_only_fields = fields

    def get_download_ready(self, obj):
        return bool(obj.result_file)


class NomineeSerializer(CleanModelSerializer):
    class Meta:
        model = Nominee
        fields = ["name", "relation", "contact"]
