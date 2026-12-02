import uuid

from django.db import models

from apps.core.models import BaseModel
from apps.users.models import Profile


class WorkezQuote(BaseModel):
    quote_ref = models.CharField(max_length=64, unique=True)
    profile = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="workez_quotes")
    workspace_ref = models.CharField(max_length=36)
    tier = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.CharField(max_length=300)
    expires_at = models.DateTimeField()
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["workspace_ref", "-created_at"], name="workez_quote_workspace")]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="workez_quote_amount_positive")
        ]

    def __str__(self):
        return self.quote_ref


class OutboundEvent(BaseModel):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        SENT = "SENT"
        FAILED = "FAILED"

    event_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    kind = models.CharField(max_length=60)
    workspace_ref = models.CharField(max_length=36)
    subject_id = models.BigIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.CharField(max_length=200, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["status", "updated_at"], name="workez_event_status")]

    def __str__(self):
        return f"{self.kind} {self.event_id}"
