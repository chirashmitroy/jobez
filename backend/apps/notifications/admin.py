from django.contrib import admin, messages

from apps.core.exceptions import RuleBroken
from apps.notifications.broadcasts import approve_broadcast
from apps.notifications.models import Broadcast, Notification, NotificationDelivery, NotificationTemplate
from apps.notifications.rendering import forget_template


class DeliveryInline(admin.TabularInline):
    model = NotificationDelivery
    extra = 0
    can_delete = False
    readonly_fields = ["channel", "status", "attempts", "provider_ref", "error", "sent_at", "delivered_at"]


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["id", "recipient", "template_key", "category", "is_read", "created_at"]
    list_filter = ["category", "is_read", "template_key"]
    search_fields = ["template_key", "recipient__account__email"]
    readonly_fields = [
        "recipient",
        "template",
        "template_key",
        "category",
        "title",
        "body",
        "data",
        "dedupe_key",
    ]
    inlines = [DeliveryInline]


@admin.register(NotificationTemplate)
class NotificationTemplateAdmin(admin.ModelAdmin):
    list_display = ["key", "category", "is_mandatory", "channels", "is_active"]
    list_filter = ["category", "is_mandatory"]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        forget_template(obj.key)


@admin.register(Broadcast)
class BroadcastAdmin(admin.ModelAdmin):
    list_display = [
        "title",
        "segment",
        "status",
        "created_by",
        "approved_by",
        "scheduled_at",
        "recipient_count",
    ]
    readonly_fields = ["created_by", "approved_by", "status", "recipient_count"]
    actions = ["approve"]

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

    @admin.action(description="Approve (must be a different staff member)")
    def approve(self, request, queryset):
        for broadcast in queryset:
            try:
                approve_broadcast(broadcast, request.user)
            except RuleBroken as error:
                self.message_user(request, error.message, messages.WARNING)
