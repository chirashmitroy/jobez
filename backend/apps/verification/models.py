from django.conf import settings
from django.db import models

from apps.billing.models import Purchase, Subscription
from apps.core.models import BaseModel
from apps.core.scanning import ScanStatus
from apps.core.storage import credential_upload_path, evidence_upload_path, private_storage
from apps.market.models import Skill
from apps.users.models import Profile


class Funding(models.TextChoices):
    FREE = "FREE"
    PLAN = "PLAN"
    PURCHASE = "PURCHASE"


class Credential(BaseModel):
    class Kind(models.TextChoices):
        DEGREE = "DEGREE"
        CERTIFICATE = "CERTIFICATE"
        PROJECT = "PROJECT"

    class Level(models.TextChoices):
        SELF = "SELF"
        DOCUMENT = "DOCUMENT"
        CONFIRMED = "CONFIRMED"

    class Badge(models.TextChoices):
        NONE = "NONE"
        DIGILOCKER = "DIGILOCKER"
        FMC_VERIFIED = "FMC_VERIFIED"

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="credentials")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    title = models.CharField(max_length=150)
    issuer = models.CharField(max_length=150)
    year = models.PositiveSmallIntegerField()
    reference_contact = models.EmailField(blank=True)
    link = models.URLField(max_length=500, blank=True)
    document = models.FileField(upload_to=credential_upload_path, storage=private_storage, blank=True)
    scan_status = models.CharField(max_length=10, choices=ScanStatus.choices, default=ScanStatus.PENDING)
    skills = models.ManyToManyField(Skill, blank=True, related_name="+")
    level = models.CharField(max_length=10, choices=Level.choices, default=Level.SELF)
    badge = models.CharField(max_length=12, choices=Badge.choices, default=Badge.NONE)
    external_ref = models.CharField(max_length=120, blank=True, default="")
    verified_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "external_ref"],
                condition=~models.Q(external_ref=""),
                name="credential_external_once",
            )
        ]

    def __str__(self):
        return self.title


class VerificationCase(BaseModel):
    class Method(models.TextChoices):
        DIGILOCKER = "DIGILOCKER"
        MANUAL = "MANUAL"

    class Status(models.TextChoices):
        AWAITING_PAYMENT = "AWAITING_PAYMENT"
        QUEUED = "QUEUED"
        IN_REVIEW = "IN_REVIEW"
        VERIFIED = "VERIFIED"
        REJECTED = "REJECTED"
        INCONCLUSIVE = "INCONCLUSIVE"

    credential = models.ForeignKey(Credential, on_delete=models.CASCADE, related_name="cases")
    method = models.CharField(max_length=12, choices=Method.choices)
    status = models.CharField(max_length=20, choices=Status.choices)
    funding = models.CharField(max_length=10, choices=Funding.choices)
    subscription = models.ForeignKey(
        Subscription, null=True, blank=True, on_delete=models.PROTECT, related_name="verification_cases"
    )
    purchase = models.ForeignKey(Purchase, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    outcome_note = models.TextField(max_length=2000, blank=True)
    suspected_forgery = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=["status", "created_at"], name="verification_queue")]

    def __str__(self):
        return f"Case {self.pk} [{self.status}]"


class CaseEvidence(models.Model):
    case = models.ForeignKey(VerificationCase, on_delete=models.CASCADE, related_name="evidence")
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    note = models.TextField(max_length=2000)
    file = models.FileField(upload_to=evidence_upload_path, storage=private_storage, blank=True)
    scan_status = models.CharField(max_length=10, choices=ScanStatus.choices, default=ScanStatus.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Evidence {self.pk} on case {self.case_id}"


class SkillAssessment(BaseModel):
    class Status(models.TextChoices):
        AWAITING_PAYMENT = "AWAITING_PAYMENT"
        INVITED = "INVITED"
        COMPLETED = "COMPLETED"
        EXPIRED = "EXPIRED"

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="assessments")
    skill = models.ForeignKey(Skill, on_delete=models.PROTECT, related_name="+")
    provider = models.CharField(max_length=40, blank=True)
    provider_ref = models.CharField(max_length=120, blank=True, db_index=True)
    test_url = models.URLField(max_length=500, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices)
    score = models.FloatField(null=True, blank=True)
    passed = models.BooleanField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    funding = models.CharField(max_length=10, choices=Funding.choices)
    purchase = models.ForeignKey(Purchase, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    subscription = models.ForeignKey(
        Subscription, null=True, blank=True, on_delete=models.PROTECT, related_name="assessments"
    )

    class Meta:
        indexes = [models.Index(fields=["profile", "skill", "-created_at"], name="assessment_recent")]

    def __str__(self):
        return f"{self.skill_id} for {self.profile_id} [{self.status}]"
