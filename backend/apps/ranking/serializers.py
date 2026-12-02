from rest_framework import serializers

from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.ranking.models import ApplicationScore


class ApplicantSummarySerializer(CleanSerializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(source="full_name", read_only=True)
    avatar_url = serializers.CharField(read_only=True)
    work_mode = serializers.CharField(read_only=True)


class ProposalSerializer(CleanSerializer):
    cover_note = serializers.CharField(read_only=True)
    quoted_amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    timeline_days = serializers.IntegerField(read_only=True)


class RankedApplicantSerializer(CleanModelSerializer):
    application_id = serializers.IntegerField(read_only=True)
    applicant = ApplicantSummarySerializer(source="application.applicant", read_only=True)
    proposal = ProposalSerializer(source="application", read_only=True)
    status = serializers.CharField(source="application.status", read_only=True)
    scoring = serializers.SerializerMethodField()
    conversation_id = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationScore
        fields = [
            "application_id",
            "applicant",
            "proposal",
            "status",
            "final_score",
            "reasons",
            "is_rising",
            "distance_km",
            "eligible",
            "ineligible_reason",
            "scoring",
            "conversation_id",
        ]
        read_only_fields = fields

    def get_scoring(self, item):
        return False

    def get_conversation_id(self, item):
        return self.context.get("conversations", {}).get(item.application_id)


class UnscoredApplicantSerializer(CleanSerializer):
    application_id = serializers.IntegerField(source="id", read_only=True)
    applicant = ApplicantSummarySerializer(read_only=True)
    proposal = ProposalSerializer(source="*", read_only=True)
    status = serializers.CharField(read_only=True)
    scoring = serializers.SerializerMethodField()

    def get_scoring(self, item):
        return True


class ScoreBreakdownSerializer(CleanModelSerializer):
    class Meta:
        model = ApplicationScore
        fields = [
            "application_id",
            "eligible",
            "ineligible_reason",
            "is_rising",
            "fit",
            "reputation",
            "proximity",
            "verification",
            "proposal",
            "responsiveness",
            "bonus",
            "penalty",
            "dampener",
            "final_score",
            "distance_km",
            "reasons",
            "config_version",
            "scored_at",
        ]
        read_only_fields = fields


class PublicSkillSerializer(CleanSerializer):
    skill_id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(source="skill.name", read_only=True)
    years_experience = serializers.DecimalField(max_digits=4, decimal_places=1, read_only=True)
    level = serializers.CharField(read_only=True)


class BadgeSerializer(CleanSerializer):
    title = serializers.CharField(read_only=True)
    kind = serializers.CharField(read_only=True)
    badge = serializers.CharField(read_only=True)
    verified_by = serializers.SerializerMethodField()
    verified_at = serializers.DateTimeField(read_only=True)

    def get_verified_by(self, credential):
        return "DigiLocker" if credential.badge == "DIGILOCKER" else "FMC"


class PublicProfileSerializer(CleanSerializer):
    id = serializers.IntegerField(source="profile.id", read_only=True)
    name = serializers.CharField(source="profile.full_name", read_only=True)
    avatar_url = serializers.CharField(source="profile.avatar_url", read_only=True)
    bio = serializers.CharField(source="profile.bio", read_only=True)
    company_name = serializers.CharField(source="profile.company_name", read_only=True)
    work_mode = serializers.CharField(source="profile.work_mode", read_only=True)
    member_since = serializers.DateTimeField(source="profile.created_at", read_only=True)
    rating = serializers.FloatField(read_only=True)
    completed_projects = serializers.IntegerField(read_only=True)
    review_count = serializers.IntegerField(read_only=True)
    skills = PublicSkillSerializer(many=True, read_only=True)
    badges = BadgeSerializer(many=True, read_only=True)
    fmc_statement = serializers.CharField(read_only=True)
