from django.conf import settings
from django.db import models

from apps.core.models import BaseModel
from apps.users.models import Profile


class Category(models.TextChoices):
    SECURITY = "SECURITY"
    BILLING = "BILLING"
    MARKETPLACE = "MARKETPLACE"
    CHAT = "CHAT"
    VERIFICATION = "VERIFICATION"
    CASE = "CASE"
    PRIVACY = "PRIVACY"
    ANNOUNCEMENT = "ANNOUNCEMENT"


class Channel(models.TextChoices):
    IN_APP = "IN_APP"
    REALTIME = "REALTIME"
    SMS = "SMS"
    EMAIL = "EMAIL"
    PUSH = "PUSH"


class NotificationTemplate(BaseModel):
    key = models.CharField(max_length=80, unique=True)
    category = models.CharField(max_length=20, choices=Category.choices)
    is_mandatory = models.BooleanField(default=False)
    title_template = models.CharField(max_length=150)
    body_template = models.TextField(max_length=2000)
    channels = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.key


class Broadcast(BaseModel):
    class Segment(models.TextChoices):
        ALL = "ALL"
        PLAN_TIER = "PLAN_TIER"
        CITY = "CITY"
        HAS_ACTIVE_PLAN = "HAS_ACTIVE_PLAN"
        NO_ACTIVE_PLAN = "NO_ACTIVE_PLAN"

    class Status(models.TextChoices):
        DRAFT = "DRAFT"
        APPROVED = "APPROVED"
        SENDING = "SENDING"
        SENT = "SENT"

    title = models.CharField(max_length=150)
    body = models.TextField(max_length=2000)
    segment = models.CharField(max_length=20, choices=Segment.choices, default=Segment.ALL)
    segment_value = models.CharField(max_length=80, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    scheduled_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    recipient_count = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.title


class Notification(BaseModel):
    recipient = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="notifications")
    template = models.ForeignKey(NotificationTemplate, null=True, on_delete=models.PROTECT, related_name="+")
    template_key = models.CharField(max_length=80)
    category = models.CharField(max_length=20, choices=Category.choices)
    title = models.CharField(max_length=150)
    body = models.TextField(max_length=2000)
    data = models.JSONField(default=dict)
    dedupe_key = models.CharField(max_length=120, blank=True, default="")
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    broadcast = models.ForeignKey(
        Broadcast, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["recipient", "dedupe_key"],
                condition=~models.Q(dedupe_key=""),
                name="notification_recipient_dedupe",
            )
        ]
        indexes = [
            models.Index(fields=["recipient", "is_read", "-created_at"], name="notification_inbox"),
            models.Index(fields=["template_key", "-created_at"], name="notification_template"),
        ]

    def __str__(self):
        return f"{self.template_key} -> {self.recipient_id}"


class NotificationDelivery(models.Model):
    class Status(models.TextChoices):
        QUEUED = "QUEUED"
        SENT = "SENT"
        DELIVERED = "DELIVERED"
        READ = "READ"
        FAILED = "FAILED"
        SKIPPED_MUTED = "SKIPPED_MUTED"

    notification = models.ForeignKey(Notification, on_delete=models.CASCADE, related_name="deliveries")
    channel = models.CharField(max_length=10, choices=Channel.choices)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.QUEUED)
    attempts = models.PositiveSmallIntegerField(default=0)
    provider_ref = models.CharField(max_length=80, blank=True, db_index=True)
    error = models.CharField(max_length=200, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["channel", "status"], name="delivery_channel_status")]

    def __str__(self):
        return f"{self.channel} {self.status} for {self.notification_id}"


class NotificationPreference(models.Model):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="notification_preferences")
    category = models.CharField(max_length=20, choices=Category.choices)
    in_app = models.BooleanField(default=True)
    realtime = models.BooleanField(default=True)
    sms = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile", "category"], name="preference_once")]

    def __str__(self):
        return f"{self.profile_id} {self.category}"
