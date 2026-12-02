from django.conf import settings
from django.db import models

from apps.core.models import BaseModel
from apps.users.models import Profile


class ContentType(models.TextChoices):
    PROFILE = "PROFILE"
    PROJECT = "PROJECT"
    APPLICATION = "APPLICATION"
    MESSAGE = "MESSAGE"


class Decision(models.TextChoices):
    ALLOW = "ALLOW"
    HOLD = "HOLD"
    BLOCK = "BLOCK"
    WARN = "WARN"


class RiskRule(BaseModel):
    class Kind(models.TextChoices):
        PAYMENT_REQUEST = "PAYMENT_REQUEST"
        CONTACT = "CONTACT"
        SHORTENER = "SHORTENER"
        BLOCKED_DOMAIN = "BLOCKED_DOMAIN"
        TOO_GOOD = "TOO_GOOD"
        CUSTOM = "CUSTOM"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    pattern = models.CharField(max_length=200)
    is_regex = models.BooleanField(default=False)
    points = models.PositiveSmallIntegerField()
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.kind}: {self.pattern}"


class RiskAssessment(BaseModel):
    content_type = models.CharField(max_length=20, choices=ContentType.choices)
    object_id = models.BigIntegerField(null=True, blank=True)
    author = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="risk_assessments")
    score = models.FloatField()
    decision = models.CharField(max_length=10, choices=Decision.choices)
    reasons = models.JSONField(default=list)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    final_decision = models.CharField(max_length=10, choices=Decision.choices, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["decision", "reviewed_at"], name="risk_queue"),
            models.Index(fields=["content_type", "object_id"], name="risk_content"),
        ]

    def __str__(self):
        return f"{self.content_type}#{self.object_id} {self.decision} ({self.score})"


class DeviceSighting(models.Model):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="device_sightings")
    device_hash = models.CharField(max_length=64, db_index=True)
    ip_hash = models.CharField(max_length=64, blank=True)
    first_seen = models.DateTimeField(auto_now_add=True)
    last_seen = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile", "device_hash"], name="device_profile_hash")]
        indexes = [models.Index(fields=["device_hash", "last_seen"], name="device_recent")]

    def __str__(self):
        return f"{self.profile_id} on {self.device_hash[:8]}"


class TrackRecord(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="track_record")
    completed_projects = models.PositiveIntegerField(default=0)
    rating = models.FloatField(default=0)
    credibility = models.FloatField(default=0.2)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.profile_id}: {self.completed_projects} projects"


class Report(BaseModel):
    class Reason(models.TextChoices):
        SCAM = "SCAM"
        SPAM = "SPAM"
        FAKE_PROFILE = "FAKE_PROFILE"
        ABUSE = "ABUSE"
        OTHER = "OTHER"

    class Status(models.TextChoices):
        OPEN = "OPEN"
        ACTIONED = "ACTIONED"
        DISMISSED = "DISMISSED"

    reporter = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="reports_made")
    target_profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="reports_received")
    content_type = models.CharField(max_length=20, choices=ContentType.choices)
    object_id = models.BigIntegerField(null=True, blank=True)
    reason = models.CharField(max_length=20, choices=Reason.choices)
    details = models.TextField(max_length=5000, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    priority = models.IntegerField(default=0)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    handled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["reporter", "target_profile", "content_type", "object_id"],
                name="report_once_per_target",
                nulls_distinct=False,
            )
        ]
        indexes = [models.Index(fields=["status", "-priority", "created_at"], name="report_queue")]

    def __str__(self):
        return f"{self.reason} on {self.target_profile_id}"


class Strike(BaseModel):
    class Level(models.TextChoices):
        WARNING = "WARNING"
        RESTRICTION = "RESTRICTION"
        BAN = "BAN"

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="strikes")
    level = models.CharField(max_length=12, choices=Level.choices)
    reason = models.TextField(max_length=2000)
    report = models.ForeignKey(
        Report, null=True, blank=True, on_delete=models.SET_NULL, related_name="strikes"
    )
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        indexes = [models.Index(fields=["profile", "is_active"], name="strike_active")]

    def __str__(self):
        return f"{self.level} for {self.profile_id}"


class Appeal(BaseModel):
    class Status(models.TextChoices):
        OPEN = "OPEN"
        UPHELD = "UPHELD"
        OVERTURNED = "OVERTURNED"

    strike = models.OneToOneField(Strike, on_delete=models.CASCADE, related_name="appeal")
    text = models.TextField(max_length=5000)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Appeal on strike {self.strike_id} [{self.status}]"


class Flag(BaseModel):
    class Kind(models.TextChoices):
        VELOCITY = "VELOCITY"
        SHARED_DEVICE = "SHARED_DEVICE"
        SHARED_PAYMENT = "SHARED_PAYMENT"
        REVIEW_RING = "REVIEW_RING"
        FORGED_DOCUMENT = "FORGED_DOCUMENT"
        KYC_MISMATCH = "KYC_MISMATCH"
        CHARGEBACK = "CHARGEBACK"
        INFECTED_UPLOAD = "INFECTED_UPLOAD"

    class Status(models.TextChoices):
        OPEN = "OPEN"
        CONFIRMED = "CONFIRMED"
        DISMISSED = "DISMISSED"

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="flags")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    details = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    dedupe_key = models.CharField(max_length=120, blank=True, default="")
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    handled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "dedupe_key"],
                condition=models.Q(status="OPEN") & ~models.Q(dedupe_key=""),
                name="flag_open_dedupe",
            )
        ]
        indexes = [models.Index(fields=["status", "created_at"], name="flag_queue")]

    def __str__(self):
        return f"{self.kind} on {self.profile_id}"
