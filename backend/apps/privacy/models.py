from django.conf import settings
from django.db import models

from apps.cases.models import Case
from apps.core.models import BaseModel
from apps.core.storage import private_storage, random_name
from apps.users.models import Profile


def export_upload_path(instance, filename):
    return random_name("exports", filename)


class Purpose(models.TextChoices):
    ACCOUNT = "ACCOUNT"
    MARKETPLACE = "MARKETPLACE"
    LOCATION = "LOCATION"
    VERIFICATION = "VERIFICATION"
    ANALYTICS = "ANALYTICS"
    MARKETING = "MARKETING"


MANDATORY_PURPOSES = (Purpose.ACCOUNT, Purpose.MARKETPLACE)


class PrivacyNotice(models.Model):
    version = models.CharField(max_length=20, unique=True)
    url = models.URLField()
    summary = models.TextField()
    effective_at = models.DateTimeField()
    is_current = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["is_current"], condition=models.Q(is_current=True), name="one_current_notice"
            )
        ]

    def __str__(self):
        return f"Notice {self.version}"


class ConsentRecord(models.Model):
    class Source(models.TextChoices):
        SIGN_UP = "SIGN_UP"
        SETTINGS = "SETTINGS"
        RENEWAL = "RENEWAL"

    profile = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="consents")
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    notice_version = models.CharField(max_length=20)
    granted = models.BooleanField()
    at = models.DateTimeField(auto_now_add=True)
    ip_hash = models.CharField(max_length=64, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices)

    class Meta:
        indexes = [models.Index(fields=["profile", "purpose", "-at"], name="consent_latest")]

    def __str__(self):
        return f"{self.purpose} {'granted' if self.granted else 'withdrawn'}"


class AgeDeclaration(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="age_declaration")
    is_adult = models.BooleanField()
    declared_at = models.DateTimeField(auto_now_add=True)
    ip_hash = models.CharField(max_length=64, blank=True)

    def __str__(self):
        return f"Age declaration of {self.profile_id}"


class DataRequest(BaseModel):
    class Kind(models.TextChoices):
        ACCESS = "ACCESS"
        CORRECTION = "CORRECTION"
        ERASURE = "ERASURE"
        NOMINATION = "NOMINATION"
        GRIEVANCE = "GRIEVANCE"
        LAW_ENFORCEMENT = "LAW_ENFORCEMENT"

    class Status(models.TextChoices):
        RECEIVED = "RECEIVED"
        IN_PROGRESS = "IN_PROGRESS"
        COMPLETED = "COMPLETED"
        REJECTED = "REJECTED"
        ON_HOLD = "ON_HOLD"
        CANCELLED = "CANCELLED"

    profile = models.ForeignKey(
        Profile, null=True, blank=True, on_delete=models.SET_NULL, related_name="data_requests"
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.RECEIVED)
    details = models.TextField(blank=True)
    due_at = models.DateTimeField()
    grace_ends_at = models.DateTimeField(null=True, blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    resolution = models.TextField(blank=True)
    result_file = models.FileField(storage=private_storage, upload_to=export_upload_path, blank=True)
    result_expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["profile", "kind", "-created_at"], name="data_request_own"),
            models.Index(fields=["status", "due_at"], name="data_request_due"),
        ]

    def __str__(self):
        return f"{self.kind} request {self.pk}"


class Nominee(BaseModel):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="nominee")
    name = models.CharField(max_length=160)
    relation = models.CharField(max_length=60)
    contact = models.CharField(max_length=160)

    def __str__(self):
        return f"Nominee of {self.profile_id}"


class LegalHold(models.Model):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="legal_holds")
    case = models.ForeignKey(Case, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reason = models.CharField(max_length=300)
    placed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    placed_at = models.DateTimeField(auto_now_add=True)
    release_after = models.DateTimeField(null=True, blank=True)
    released_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    released_at = models.DateTimeField(null=True, blank=True)
    release_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "case"],
                condition=models.Q(released_at__isnull=True),
                name="one_open_hold_per_case",
            )
        ]
        indexes = [models.Index(fields=["released_at", "release_after"], name="hold_release_due")]

    def __str__(self):
        return f"Hold on {self.profile_id}"


class RetentionRule(models.Model):
    class Action(models.TextChoices):
        DELETE = "DELETE"
        ANONYMISE = "ANONYMISE"

    key = models.CharField(max_length=40, unique=True)
    description = models.CharField(max_length=200)
    keep_days = models.PositiveIntegerField()
    action = models.CharField(max_length=10, choices=Action.choices)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.key


class RetentionRun(models.Model):
    rule = models.ForeignKey(RetentionRule, on_delete=models.PROTECT, related_name="runs")
    started_at = models.DateTimeField(auto_now_add=True)
    duration_ms = models.PositiveIntegerField(default=0)
    affected = models.PositiveIntegerField(default=0)
    skipped_held = models.PositiveIntegerField(default=0)
    dry_run = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.rule_id} run {self.started_at:%Y-%m-%d}"


class Breach(BaseModel):
    class Severity(models.TextChoices):
        LOW = "LOW"
        MEDIUM = "MEDIUM"
        HIGH = "HIGH"
        CRITICAL = "CRITICAL"

    class Status(models.TextChoices):
        OPEN = "OPEN"
        CONTAINED = "CONTAINED"
        CLOSED = "CLOSED"

    detected_at = models.DateTimeField()
    description = models.TextField()
    data_categories = models.JSONField(default=list)
    affected_count = models.PositiveIntegerField(default=0)
    severity = models.CharField(max_length=10, choices=Severity.choices)
    contained_at = models.DateTimeField(null=True, blank=True)
    board_notified_at = models.DateTimeField(null=True, blank=True)
    users_notified_at = models.DateTimeField(null=True, blank=True)
    certin_reported_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    notice_requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    notice_profile_ids = models.JSONField(default=list, blank=True)

    def __str__(self):
        return f"Breach {self.pk} [{self.severity}]"


class PersonalDataAccess(models.Model):
    account = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    profile = models.ForeignKey(Profile, null=True, on_delete=models.SET_NULL, related_name="+")
    case = models.ForeignKey(Case, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reason_code = models.CharField(max_length=30, blank=True)
    reason_text = models.CharField(max_length=300, blank=True)
    page = models.CharField(max_length=120)
    at = models.DateTimeField(auto_now_add=True)
    ip_hash = models.CharField(max_length=64, blank=True)

    class Meta:
        indexes = [models.Index(fields=["account", "-at"], name="pda_account_at")]

    def __str__(self):
        return f"{self.page} by {self.account_id}"


class Processor(models.Model):
    name = models.CharField(max_length=120)
    purpose = models.CharField(max_length=200)
    data_shared = models.CharField(max_length=300)
    location = models.CharField(max_length=80)

    def __str__(self):
        return self.name
