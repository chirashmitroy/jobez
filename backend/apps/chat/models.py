from django.db import models

from apps.core.models import BaseModel
from apps.core.scanning import ScanStatus
from apps.core.storage import attachment_upload_path, private_storage
from apps.interactions.models import Application
from apps.users.models import Profile


class Conversation(BaseModel):
    class Kind(models.TextChoices):
        DIRECT = "DIRECT"
        GROUP = "GROUP"

    kind = models.CharField(max_length=10, choices=Kind.choices)
    name = models.CharField(max_length=80, blank=True)
    created_by = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="+")
    direct_key = models.CharField(max_length=60, blank=True, default="")
    application = models.ForeignKey(
        Application, null=True, blank=True, on_delete=models.SET_NULL, related_name="conversations"
    )
    last_message_at = models.DateTimeField(null=True, blank=True)
    safety_warning = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["direct_key"], condition=~models.Q(direct_key=""), name="conversation_direct_key"
            )
        ]

    def __str__(self):
        return self.name or f"Conversation {self.pk}"


class ConversationMember(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="members")
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="conversation_memberships")
    is_admin = models.BooleanField(default=False)
    unread_count = models.PositiveIntegerField(default=0)
    last_read_at = models.DateTimeField(null=True, blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["conversation", "profile"], name="member_once")]
        indexes = [models.Index(fields=["profile", "conversation"], name="member_profile")]

    def __str__(self):
        return f"{self.profile_id} in {self.conversation_id}"


class Message(BaseModel):
    class RiskDecision(models.TextChoices):
        ALLOW = "ALLOW"
        WARN = "WARN"
        BLOCK = "BLOCK"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="messages_sent")
    body = models.TextField(max_length=5000, blank=True)
    attachment = models.FileField(upload_to=attachment_upload_path, storage=private_storage, blank=True)
    scan_status = models.CharField(max_length=10, choices=ScanStatus.choices, default=ScanStatus.PENDING)
    attachment_name = models.CharField(max_length=150, blank=True)
    risk_decision = models.CharField(max_length=10, choices=RiskDecision.choices, default=RiskDecision.ALLOW)
    is_hidden = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=["conversation", "-created_at", "-id"], name="message_page")]

    def __str__(self):
        return f"Message {self.pk} in {self.conversation_id}"


class ReplyTiming(models.Model):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="reply_timings")
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="+")
    minutes = models.FloatField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile", "conversation"], name="reply_timing_once")]
        indexes = [models.Index(fields=["profile", "-created_at"], name="reply_timing_recent")]

    def __str__(self):
        return f"{self.profile_id}: {self.minutes} min"
