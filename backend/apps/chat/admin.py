from django.contrib import admin

from apps.chat.models import Conversation, Message


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ["id", "kind", "name", "application", "last_message_at", "safety_warning"]
    list_filter = ["kind", "safety_warning"]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["id", "conversation", "sender", "risk_decision", "is_hidden", "created_at"]
    list_filter = ["risk_decision", "is_hidden"]
    readonly_fields = ["conversation", "sender", "body", "attachment", "risk_decision"]
