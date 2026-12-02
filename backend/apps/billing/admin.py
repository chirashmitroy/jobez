from django.contrib import admin, messages

from apps.billing.models import (
    BillingProfile,
    Coupon,
    CreditNote,
    Invoice,
    LedgerEntry,
    Payment,
    Plan,
    Purchase,
    Refund,
    Subscription,
    WebhookEvent,
)
from apps.billing.services.refunds import approve_refund
from apps.core.exceptions import RuleBroken


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ["display_name", "tier", "duration_months", "price", "is_active"]
    list_filter = ["tier", "is_active"]


@admin.register(Subscription)
class SubscriptionAdmin(ReadOnlyAdmin):
    list_display = ["id", "profile", "plan", "status", "starts_at", "ends_at", "cancel_reason"]
    list_filter = ["status"]


@admin.register(Purchase)
class PurchaseAdmin(ReadOnlyAdmin):
    list_display = ["id", "profile", "kind", "amount", "status"]
    list_filter = ["kind", "status"]


@admin.register(Payment)
class PaymentAdmin(ReadOnlyAdmin):
    list_display = [
        "id",
        "profile",
        "gateway_order_id",
        "gateway_payment_id",
        "amount",
        "status",
        "captured_at",
    ]
    list_filter = ["status", "method"]
    search_fields = ["gateway_order_id", "gateway_payment_id"]


@admin.register(Invoice)
class InvoiceAdmin(ReadOnlyAdmin):
    list_display = ["number", "profile", "supply_type", "total", "issued_at"]
    search_fields = ["number"]


@admin.register(CreditNote)
class CreditNoteAdmin(ReadOnlyAdmin):
    list_display = ["number", "invoice", "reason", "total", "issued_at"]


@admin.register(Refund)
class RefundAdmin(admin.ModelAdmin):
    list_display = ["id", "payment", "amount", "status", "requested_by", "approved_by", "created_at"]
    list_filter = ["status"]
    readonly_fields = [
        "payment",
        "amount",
        "status",
        "gateway_refund_id",
        "requested_by",
        "approved_by",
        "processed_at",
    ]
    actions = ["approve"]

    @admin.action(description="Approve and send to the gateway")
    def approve(self, request, queryset):
        for refund in queryset:
            try:
                approve_refund(refund, request.user)
            except RuleBroken as error:
                self.message_user(request, error.message, messages.WARNING)


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ["code", "kind", "value", "valid_until", "redeemed_count", "max_redemptions", "is_active"]
    readonly_fields = ["redeemed_count", "created_by"]

    def save_model(self, request, obj, form, change):
        obj.code = obj.code.strip().upper()
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(LedgerEntry)
class LedgerEntryAdmin(ReadOnlyAdmin):
    list_display = ["id", "kind", "amount", "profile", "reference_type", "reference_id", "created_at"]
    list_filter = ["kind"]


admin.site.register(BillingProfile)
admin.site.register(WebhookEvent, ReadOnlyAdmin)
