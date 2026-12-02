from django.contrib import admin

from apps.core.models import AuditChainHead, AuditEntry


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditEntry)
class AuditEntryAdmin(ReadOnlyAdmin):
    list_display = ["stream", "sequence", "action", "actor", "target_type", "target_id", "created_at"]
    list_filter = ["stream"]
    search_fields = ["stream", "action", "target_id"]
    ordering = ["stream", "-sequence"]


@admin.register(AuditChainHead)
class AuditChainHeadAdmin(ReadOnlyAdmin):
    list_display = ["stream", "last_sequence", "last_hash"]
