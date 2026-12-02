from django.conf import settings
from django.db import models

from apps.billing.models.plans import Purchase, Subscription
from apps.core.models import BaseModel
from apps.core.storage import private_storage, random_name
from apps.users.models import Profile


def invoice_upload_path(instance, filename):
    return random_name("invoices", filename)


class BillingProfile(BaseModel):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="billing_profile")
    legal_name = models.CharField(max_length=150)
    address_line = models.CharField(max_length=300)
    city = models.CharField(max_length=80)
    state_code = models.CharField(max_length=2)
    pincode = models.CharField(max_length=6)
    gstin = models.CharField(max_length=15, blank=True)

    def __str__(self):
        return self.legal_name


class Coupon(BaseModel):
    class Kind(models.TextChoices):
        PERCENT = "PERCENT"
        FLAT = "FLAT"

    code = models.CharField(max_length=40, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    value = models.DecimalField(max_digits=12, decimal_places=2)
    max_discount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    applies_to_tiers = models.JSONField(default=list)
    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField()
    max_redemptions = models.PositiveIntegerField(default=0)
    redeemed_count = models.PositiveIntegerField(default=0)
    per_profile_limit = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    def __str__(self):
        return self.code


class Payment(BaseModel):
    class Method(models.TextChoices):
        UPI = "UPI"
        CARD = "CARD"
        NETBANKING = "NETBANKING"
        WALLET = "WALLET"

    class Status(models.TextChoices):
        CREATED = "CREATED"
        CAPTURED = "CAPTURED"
        FAILED = "FAILED"
        REFUNDED = "REFUNDED"
        PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED"
        CHARGEBACK = "CHARGEBACK"

    profile = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="payments")
    subscription = models.ForeignKey(
        Subscription, null=True, blank=True, on_delete=models.PROTECT, related_name="payments"
    )
    purchase = models.ForeignKey(
        Purchase, null=True, blank=True, on_delete=models.PROTECT, related_name="payments"
    )
    gateway_order_id = models.CharField(max_length=60, db_index=True)
    gateway_payment_id = models.CharField(max_length=60, null=True, blank=True, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="INR")
    method = models.CharField(max_length=12, choices=Method.choices, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CREATED)
    payment_fingerprint = models.CharField(max_length=128, blank=True)
    coupon = models.ForeignKey(Coupon, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    captured_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["status", "created_at"], name="payment_status_created")]

    def __str__(self):
        return f"{self.gateway_order_id} {self.amount} [{self.status}]"


class CouponRedemption(models.Model):
    coupon = models.ForeignKey(Coupon, on_delete=models.PROTECT, related_name="redemptions")
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="+")
    subscription = models.ForeignKey(Subscription, on_delete=models.CASCADE, related_name="+")
    discount_amount = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["coupon", "profile", "subscription"], name="redemption_once")
        ]

    def __str__(self):
        return f"{self.coupon_id} by {self.profile_id}"


class DocumentSequence(models.Model):
    kind = models.CharField(max_length=10)
    financial_year = models.CharField(max_length=7)
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["kind", "financial_year"], name="sequence_kind_year")]

    def __str__(self):
        return f"{self.kind} {self.financial_year}: {self.last_number}"


class TaxDocument(BaseModel):
    number = models.CharField(max_length=30, unique=True)
    financial_year = models.CharField(max_length=7)
    sequence = models.PositiveIntegerField()
    taxable_value = models.DecimalField(max_digits=12, decimal_places=2)
    cgst = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    sgst = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    igst = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    pdf = models.FileField(upload_to=invoice_upload_path, storage=private_storage, blank=True)
    issued_at = models.DateTimeField()

    class Meta:
        abstract = True


class Invoice(TaxDocument):
    class SupplyType(models.TextChoices):
        B2B = "B2B"
        B2C = "B2C"

    payment = models.OneToOneField(Payment, on_delete=models.PROTECT, related_name="invoice")
    profile = models.ForeignKey(Profile, on_delete=models.PROTECT, related_name="invoices")
    buyer_legal_name = models.CharField(max_length=150)
    buyer_address = models.CharField(max_length=400)
    buyer_state_code = models.CharField(max_length=2)
    buyer_gstin = models.CharField(max_length=15, blank=True)
    supply_type = models.CharField(max_length=3, choices=SupplyType.choices)
    place_of_supply = models.CharField(max_length=2)
    lines = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["financial_year", "sequence"], name="invoice_year_sequence")
        ]

    def __str__(self):
        return self.number


class Refund(BaseModel):
    class Status(models.TextChoices):
        REQUESTED = "REQUESTED"
        PROCESSING = "PROCESSING"
        PROCESSED = "PROCESSED"
        FAILED = "FAILED"

    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=300)
    credit_reason = models.CharField(max_length=20, default="REFUND")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.REQUESTED)
    gateway_refund_id = models.CharField(max_length=60, blank=True, db_index=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    processed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Refund {self.amount} [{self.status}]"


class CreditNote(TaxDocument):
    class Reason(models.TextChoices):
        REFUND = "REFUND"
        PRICE_ADJUSTMENT = "PRICE_ADJUSTMENT"
        GOODWILL = "GOODWILL"
        CANCELLATION = "CANCELLATION"

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="credit_notes")
    reason = models.CharField(max_length=20, choices=Reason.choices)
    refund = models.OneToOneField(
        Refund, null=True, blank=True, on_delete=models.PROTECT, related_name="credit_note"
    )
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["financial_year", "sequence"], name="credit_note_year_sequence")
        ]

    def __str__(self):
        return self.number


class LedgerEntry(models.Model):
    class Kind(models.TextChoices):
        PAYMENT = "PAYMENT"
        REFUND = "REFUND"
        CHARGEBACK = "CHARGEBACK"
        CHARGEBACK_REVERSAL = "CHARGEBACK_REVERSAL"
        PAYOUT = "PAYOUT"
        PAYOUT_REVERSAL = "PAYOUT_REVERSAL"
        RECOVERY = "RECOVERY"
        ADJUSTMENT = "ADJUSTMENT"
        RESERVE = "RESERVE"

    kind = models.CharField(max_length=20, choices=Kind.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    currency = models.CharField(max_length=3, default="INR")
    profile = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reference_type = models.CharField(max_length=40)
    reference_id = models.CharField(max_length=40)
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "ledger entries"
        indexes = [models.Index(fields=["kind", "created_at"], name="ledger_kind_created")]

    def __str__(self):
        return f"{self.kind} {self.amount}"
