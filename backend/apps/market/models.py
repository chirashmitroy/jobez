from django.db import models
from django.utils import timezone

from apps.core.models import BaseModel
from apps.users.models import Profile


class ProjectType(BaseModel):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)

    def __str__(self):
        return self.name


class Industry(BaseModel):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)

    class Meta:
        verbose_name_plural = "industries"

    def __str__(self):
        return self.name


class Skill(BaseModel):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True)
    category = models.CharField(max_length=80, blank=True)
    is_technical = models.BooleanField(default=False)

    def __str__(self):
        return self.name


class SkillLevel(models.TextChoices):
    SELF = "SELF"
    DOCUMENT = "DOCUMENT"
    ASSESSED = "ASSESSED"
    CONFIRMED = "CONFIRMED"
    PLATFORM = "PLATFORM"


class ProfileSkill(BaseModel):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="skills")
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT, related_name="+")
    years_experience = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    has_document = models.BooleanField(default=False)
    has_confirmed_credential = models.BooleanField(default=False)
    assessed_until = models.DateTimeField(null=True, blank=True)
    platform_verified = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile", "skill"], name="profile_skill_once")]

    def __str__(self):
        return f"{self.profile_id}: {self.skill_id}"

    @property
    def level(self):
        if self.platform_verified:
            return SkillLevel.PLATFORM
        if self.has_confirmed_credential:
            return SkillLevel.CONFIRMED
        if self.assessed_until and self.assessed_until > timezone.now():
            return SkillLevel.ASSESSED
        if self.has_document:
            return SkillLevel.DOCUMENT
        return SkillLevel.SELF


class Project(BaseModel):
    class WorkMode(models.TextChoices):
        REMOTE = "REMOTE"
        ONSITE = "ONSITE"
        HYBRID = "HYBRID"

    class DistanceRule(models.TextChoices):
        STRICT = "STRICT"
        FLEXIBLE = "FLEXIBLE"

    class Status(models.TextChoices):
        DRAFT = "DRAFT"
        ACTIVE = "ACTIVE"
        NEGOTIATING = "NEGOTIATING"
        COMPLETED = "COMPLETED"

    owner = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="projects")
    title = models.CharField(max_length=150)
    description = models.TextField(max_length=5000)
    other_info = models.TextField(max_length=5000, blank=True)
    project_type = models.ForeignKey(ProjectType, on_delete=models.PROTECT, related_name="+")
    industry = models.ForeignKey(Industry, on_delete=models.PROTECT, related_name="+")
    deadline = models.DateField(null=True, blank=True)
    work_mode = models.CharField(max_length=10, choices=WorkMode.choices)
    location_name = models.CharField(max_length=150, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    distance_rule = models.CharField(
        max_length=10, choices=DistanceRule.choices, default=DistanceRule.FLEXIBLE
    )
    max_distance_km = models.DecimalField(max_digits=6, decimal_places=2, default=50)
    rising_talent_enabled = models.BooleanField(default=True)
    payment_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    payment_terms = models.TextField(max_length=5000, blank=True)
    terms_and_conditions = models.TextField(max_length=5000, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    is_hidden = models.BooleanField(default=False)
    applicant_count = models.PositiveIntegerField(default=0)
    last_rescored_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["status", "is_hidden", "-created_at"], name="project_feed"),
            models.Index(fields=["latitude", "longitude"], name="project_lat_lng"),
            models.Index(fields=["owner", "-created_at"], name="project_owner"),
        ]

    def __str__(self):
        return self.title


class ProjectRequirement(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="requirements")
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT, related_name="+")
    is_mandatory = models.BooleanField(default=False)
    min_years = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["project", "skill"], name="requirement_once")]
        indexes = [models.Index(fields=["skill", "project"], name="requirement_skill")]

    def __str__(self):
        return f"{self.project_id} needs {self.skill_id}"


class SavedSearch(BaseModel):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="saved_searches")
    name = models.CharField(max_length=80)
    query = models.JSONField(default=dict)
    notify = models.BooleanField(default=True)

    class Meta:
        indexes = [models.Index(fields=["notify"], name="saved_search_notify")]

    def __str__(self):
        return self.name
