from rest_framework import serializers

from apps.billing.models import (
    BillingProfile,
    CreditNote,
    Invoice,
    Plan,
    Product,
    Purchase,
    Refund,
    Subscription,
)
from apps.core.serializers import CleanModelSerializer, CleanSerializer
from apps.core.validators import validate_gstin


class PlanSerializer(CleanModelSerializer):
    class Meta:
        model = Plan
        fields = [
            "id",
            "tier",
            "display_name",
            "duration_months",
            "price",
            "currency",
            "features",
            "verification_quota",
            "assessment_quota",
        ]
        read_only_fields = fields


class SubscriptionSerializer(CleanModelSerializer):
    plan = PlanSerializer(read_only=True)

    class Meta:
        model = Subscription
        fields = ["id", "plan", "status", "starts_at", "ends_at", "cancel_requested_at", "created_at"]
        read_only_fields = fields


class PurchaseSerializer(CleanModelSerializer):
    class Meta:
        model = Purchase
        fields = ["id", "kind", "amount", "currency", "status", "created_at"]
        read_only_fields = fields


class SubscriptionCreateSerializer(CleanSerializer):
    plan_id = serializers.PrimaryKeyRelatedField(
        queryset=Plan.objects.filter(is_active=True, product=Product.MARKETPLACE), source="plan"
    )
    coupon_code = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")


class CouponCheckSerializer(CleanSerializer):
    code = serializers.CharField(max_length=40)
    plan_id = serializers.PrimaryKeyRelatedField(
        queryset=Plan.objects.filter(is_active=True, product=Product.MARKETPLACE), source="plan"
    )


class BillingProfileSerializer(CleanModelSerializer):
    state_code = serializers.RegexField(r"^[0-9]{2}$", max_length=2)
    pincode = serializers.RegexField(r"^[1-9][0-9]{5}$", max_length=6)

    class Meta:
        model = BillingProfile
        fields = ["legal_name", "address_line", "city", "state_code", "pincode", "gstin"]

    def validate_gstin(self, value):
        return validate_gstin(value) if value else ""


class InvoiceSerializer(CleanModelSerializer):
    class Meta:
        model = Invoice
        fields = [
            "id",
            "number",
            "issued_at",
            "supply_type",
            "taxable_value",
            "cgst",
            "sgst",
            "igst",
            "total",
        ]
        read_only_fields = fields


class CreditNoteSerializer(CleanModelSerializer):
    invoice_number = serializers.CharField(source="invoice.number", read_only=True)

    class Meta:
        model = CreditNote
        fields = [
            "id",
            "number",
            "invoice_number",
            "reason",
            "issued_at",
            "taxable_value",
            "cgst",
            "sgst",
            "igst",
            "total",
        ]
        read_only_fields = fields


class RefundSerializer(CleanModelSerializer):
    class Meta:
        model = Refund
        fields = ["id", "payment", "amount", "reason", "status", "created_at", "processed_at"]
        read_only_fields = fields


class RefundRequestSerializer(CleanSerializer):
    payment_id = serializers.IntegerField(min_value=1)


class CheckoutVerifySerializer(CleanSerializer):
    razorpay_order_id = serializers.CharField(max_length=60)
    razorpay_payment_id = serializers.CharField(max_length=60)
    razorpay_signature = serializers.CharField(max_length=128)
