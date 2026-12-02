from django.contrib import admin

from apps.workez_bridge.models import OutboundEvent, WorkezQuote


@admin.register(WorkezQuote)
class WorkezQuoteAdmin(admin.ModelAdmin):
    list_display = ("quote_ref", "workspace_ref", "tier", "amount", "paid_at")
    readonly_fields = (
        "quote_ref",
        "profile",
        "workspace_ref",
        "tier",
        "amount",
        "description",
        "expires_at",
        "paid_at",
    )


@admin.register(OutboundEvent)
class OutboundEventAdmin(admin.ModelAdmin):
    list_display = ("kind", "workspace_ref", "status", "attempts", "created_at")
    list_filter = ("status", "kind")
    readonly_fields = (
        "event_id",
        "kind",
        "workspace_ref",
        "subject_id",
        "status",
        "attempts",
        "last_error",
        "sent_at",
    )
