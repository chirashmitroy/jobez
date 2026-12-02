from django.db import models

from apps.core.models import BaseModel
from apps.users.models import Profile


class Tier(models.TextChoices):
    STANDARD = "STANDARD"
    INSURED = "INSURED"
    INSURED_PLUS = "INSURED_PLUS"
    WORKEZ_SOLO = "WORKEZ_SOLO"
    WORKEZ_TEAM = "WORKEZ_TEAM"
    WORKEZ_BUSINESS = "WORKEZ_BUSINESS"


class Product(models.TextChoices):
    MARKETPLACE = "MARKETPLACE"
    WORKEZ = "WORKEZ"


INSURED_TIERS = (Tier.INSURED, Tier.INSURED_PLUS)
MARKETPLACE_TIERS = (Tier.STANDARD, Tier.INSURED, Tier.INSURED_PLUS)
WORKEZ_TIERS = (Tier.WORKEZ_SOLO, Tier.WORKEZ_TEAM, Tier.WORKEZ_BUSINESS)


class Plan(BaseModel):
    product = models.CharField(max_length=12, choices=Product.choices, default=Product.MARKETPLACE)
    tier = models.CharField(max_length=20, choices=Tier.choices)
    display_name = models.CharField(max_length=80)
    duration_months = models.PositiveSmallIntegerField(choices=[(1, "1"), (6, "6"), (12, "12")])
    price = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    features = models.JSONField(default=list)
    verification_quota = models.PositiveSmallIntegerField(default=0)
    assessment_quota = models.PositiveSmallIntegerField(default=0)
    seats_included = models.PositiveIntegerField(default=0)
    spaces_included = models.PositiveIntegerField(default=0)
    storage_gb = models.PositiveIntegerField(default=0)
    staging_enabled = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tier", "duration_months"], name="plan_tier_duration"),
            models.CheckConstraint(
                condition=models.Q(product=Product.MARKETPLACE, tier__in=MARKETPLACE_TIERS)
                | models.Q(product=Product.WORKEZ, tier__in=WORKEZ_TIERS),
                name="plan_tier_matches_product",
            ),
        ]

    @property
    def code(self) -> str:
        return f"{self.tier.lower()}_{self.duration_months}m"

    def __str__(self):
        return f"{self.display_name} ({self.duration_months} months)"


class Subscription(BaseModel):
    class Status(models.TextChoices):
        PENDING = "PENDING"
        ACTIVE = "ACTIVE"
        FAILED = "FAILED"
        CANCELLED = "CANCELLED"

    profile = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    provider_ref = models.CharField(max_length=100, blank=True, db_index=True)
    payment_fingerprint = models.CharField(max_length=128, blank=True, db_index=True)
    cancel_reason = models.CharField(max_length=20, blank=True)
    cancel_requested_at = models.DateTimeField(null=True, blank=True)
    replaces = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    upgrade_credit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    workspace_ref = models.CharField(max_length=36, blank=True, default="")
    extra_seats = models.PositiveIntegerField(default=0)
    extra_spaces = models.PositiveIntegerField(default=0)
    expiry_announced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["profile", "status", "ends_at"], name="subscription_active_lookup"),
            models.Index(fields=["workspace_ref", "status", "ends_at"], name="subscription_workspace"),
        ]

    def __str__(self):
        return f"{self.plan} for {self.profile_id} [{self.status}]"


class Purchase(BaseModel):
    class Kind(models.TextChoices):
        VERIFICATION = "VERIFICATION"
        ASSESSMENT = "ASSESSMENT"
        WORKEZ_SEATS = "WORKEZ_SEATS"
        WORKEZ_SPACES = "WORKEZ_SPACES"
        PLUGIN_BUILD = "PLUGIN_BUILD"

    class Status(models.TextChoices):
        PENDING = "PENDING"
        PAID = "PAID"
        FAILED = "FAILED"
        REFUNDED = "REFUNDED"

    profile = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="purchases")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    provider_ref = models.CharField(max_length=100, blank=True, db_index=True)
    target_id = models.BigIntegerField(null=True, blank=True)
    payment_fingerprint = models.CharField(max_length=128, blank=True, db_index=True)
    workspace_ref = models.CharField(max_length=36, blank=True, default="")
    quantity = models.PositiveIntegerField(default=1)
    external_ref = models.CharField(max_length=64, blank=True, default="")

    def __str__(self):
        return f"{self.kind} {self.amount} [{self.status}]"


class WebhookEvent(models.Model):
    provider = models.CharField(max_length=40)
    event_id = models.CharField(max_length=120)
    payload_hash = models.CharField(max_length=64)
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "event_id"], name="webhook_provider_event")
        ]

    def __str__(self):
        return f"{self.provider}:{self.event_id}"
