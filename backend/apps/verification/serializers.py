from django.utils import timezone
from rest_framework import serializers

from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.core.validators import DOCUMENT_TYPES, validate_upload
from apps.market.models import Skill
from apps.verification.models import Credential, SkillAssessment, VerificationCase

MAX_DOC_IDS = 20


class CredentialWriteSerializer(CleanModelSerializer):
    year = serializers.IntegerField(min_value=1950)
    document = serializers.FileField(required=False, write_only=True)
    skill_ids = serializers.PrimaryKeyRelatedField(
        queryset=Skill.objects.all(), many=True, required=False, source="skills"
    )

    class Meta:
        model = Credential
        fields = ["kind", "title", "issuer", "year", "reference_contact", "link", "document", "skill_ids"]

    def validate_year(self, value):
        if value > timezone.localdate().year + 1:
            raise serializers.ValidationError("Year is in the future.")
        return value

    def validate_document(self, value):
        validate_upload(value, DOCUMENT_TYPES)
        return value


class CredentialSerializer(CleanModelSerializer):
    has_document = serializers.SerializerMethodField()
    skill_ids = serializers.PrimaryKeyRelatedField(source="skills", many=True, read_only=True)
    open_case_status = serializers.SerializerMethodField()

    class Meta:
        model = Credential
        fields = [
            "id",
            "kind",
            "title",
            "issuer",
            "year",
            "reference_contact",
            "link",
            "has_document",
            "skill_ids",
            "level",
            "badge",
            "verified_at",
            "revoked_at",
            "open_case_status",
        ]
        read_only_fields = fields

    def get_has_document(self, credential):
        return bool(credential.document)

    def get_open_case_status(self, credential):
        statuses = [case.status for case in credential.cases.all()]
        return statuses[-1] if statuses else None


class VerificationCaseSerializer(CleanModelSerializer):
    class Meta:
        model = VerificationCase
        fields = ["id", "credential", "method", "status", "funding", "decided_at", "outcome_note"]
        read_only_fields = fields


class DigilockerCallbackSerializer(CleanSerializer):
    code = serializers.CharField(max_length=500)


class DigilockerImportSerializer(CleanSerializer):
    token = serializers.CharField(max_length=100)
    doc_ids = serializers.ListField(child=serializers.CharField(max_length=100), max_length=MAX_DOC_IDS)


class AssessmentCreateSerializer(CleanSerializer):
    skill_id = serializers.PrimaryKeyRelatedField(queryset=Skill.objects.all(), source="skill")


class SkillAssessmentSerializer(CleanModelSerializer):
    skill_name = serializers.CharField(source="skill.name", read_only=True)

    class Meta:
        model = SkillAssessment
        fields = [
            "id",
            "skill",
            "skill_name",
            "status",
            "test_url",
            "score",
            "passed",
            "completed_at",
            "valid_until",
            "funding",
        ]
        read_only_fields = fields
