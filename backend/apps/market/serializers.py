from decimal import Decimal

from rest_framework import serializers

from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.market.models import Industry, ProfileSkill, Project, ProjectType, SavedSearch, Skill
from apps.market.selectors import is_new, saved_query_is_valid

MAX_REQUIREMENTS = 20


class ProjectWriteSerializer(CleanModelSerializer):
    project_type = serializers.PrimaryKeyRelatedField(queryset=ProjectType.objects.all())
    industry = serializers.PrimaryKeyRelatedField(queryset=Industry.objects.all())
    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False, allow_null=True
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False, allow_null=True
    )
    max_distance_km = serializers.DecimalField(
        max_digits=6, decimal_places=2, min_value=Decimal("0.5"), max_value=500, required=False
    )
    payment_amount = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    status = serializers.ChoiceField(choices=["DRAFT", "ACTIVE"], required=False)
    skill_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), max_length=MAX_REQUIREMENTS, required=False, default=list
    )
    mandatory_skill_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), max_length=MAX_REQUIREMENTS, required=False, default=list
    )
    min_years = serializers.DictField(
        child=serializers.DecimalField(max_digits=4, decimal_places=1, min_value=0, max_value=50),
        required=False,
        default=dict,
    )

    class Meta:
        model = Project
        fields = [
            "title",
            "description",
            "other_info",
            "project_type",
            "industry",
            "deadline",
            "work_mode",
            "location_name",
            "latitude",
            "longitude",
            "distance_rule",
            "max_distance_km",
            "rising_talent_enabled",
            "payment_amount",
            "currency",
            "payment_terms",
            "terms_and_conditions",
            "status",
            "skill_ids",
            "mandatory_skill_ids",
            "min_years",
        ]

    def validate(self, attrs):
        skill_ids = list(dict.fromkeys(attrs.get("skill_ids", []) + attrs.get("mandatory_skill_ids", [])))
        if len(skill_ids) > MAX_REQUIREMENTS:
            raise serializers.ValidationError(f"Add at most {MAX_REQUIREMENTS} skills.")
        if Skill.objects.filter(pk__in=skill_ids).count() != len(skill_ids):
            raise serializers.ValidationError("Unknown skill.")
        min_years = attrs.get("min_years", {})
        if not {str(key) for key in min_years} <= {str(skill_id) for skill_id in skill_ids}:
            raise serializers.ValidationError("Minimum years can only be set for listed skills.")
        return attrs

    def requirements(self):
        data = self.validated_data
        if "skill_ids" not in self.initial_data and "mandatory_skill_ids" not in self.initial_data:
            return None
        skill_ids = data.get("skill_ids", [])
        mandatory_ids = data.get("mandatory_skill_ids", [])
        mandatory = set(mandatory_ids)
        ordered = list(dict.fromkeys(skill_ids + mandatory_ids))
        min_years = {int(key): value for key, value in data.get("min_years", {}).items()}
        return [
            {
                "skill_id": skill_id,
                "is_mandatory": skill_id in mandatory,
                "min_years": min_years.get(skill_id),
            }
            for skill_id in ordered
        ]


class OwnerSummarySerializer(CleanSerializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(source="full_name", read_only=True)


class RequirementSerializer(CleanSerializer):
    skill_id = serializers.IntegerField(read_only=True)
    skill_name = serializers.CharField(source="skill.name", read_only=True)
    is_mandatory = serializers.BooleanField(read_only=True)
    min_years = serializers.DecimalField(max_digits=4, decimal_places=1, read_only=True)


class ProjectDetailSerializer(CleanModelSerializer):
    owner = OwnerSummarySerializer(read_only=True)
    project_type = serializers.CharField(source="project_type.name", read_only=True)
    industry = serializers.CharField(source="industry.name", read_only=True)
    requirements = RequirementSerializer(many=True, read_only=True)
    is_new = serializers.SerializerMethodField()
    distance_km = serializers.SerializerMethodField()
    under_review = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id",
            "owner",
            "title",
            "description",
            "other_info",
            "project_type",
            "industry",
            "deadline",
            "work_mode",
            "location_name",
            "latitude",
            "longitude",
            "distance_rule",
            "max_distance_km",
            "rising_talent_enabled",
            "payment_amount",
            "currency",
            "payment_terms",
            "terms_and_conditions",
            "status",
            "applicant_count",
            "requirements",
            "is_new",
            "distance_km",
            "under_review",
            "created_at",
        ]
        read_only_fields = fields

    def get_is_new(self, project):
        return is_new(project)

    def get_distance_km(self, project):
        return getattr(project, "distance_km", None)

    def get_under_review(self, project):
        viewer = self.context.get("viewer")
        return bool(viewer and viewer.pk == project.owner_id and project.is_hidden)


class LookupSerializer(CleanSerializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    slug = serializers.CharField(read_only=True)


class ProfileSkillSerializer(CleanModelSerializer):
    skill = serializers.PrimaryKeyRelatedField(queryset=Skill.objects.all())
    skill_name = serializers.CharField(source="skill.name", read_only=True)
    years_experience = serializers.DecimalField(max_digits=4, decimal_places=1, min_value=0, max_value=50)
    level = serializers.CharField(read_only=True)

    class Meta:
        model = ProfileSkill
        fields = ["id", "skill", "skill_name", "years_experience", "level", "assessed_until"]
        read_only_fields = ["id", "skill_name", "level", "assessed_until"]


class SavedSearchSerializer(CleanModelSerializer):
    class Meta:
        model = SavedSearch
        fields = ["id", "name", "query", "notify", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_query(self, value):
        if not saved_query_is_valid(value):
            raise serializers.ValidationError("This search is not valid.")
        return value
