from django.contrib import admin

from apps.privacy.models import (
    Breach,
    ConsentRecord,
    DataRequest,
    LegalHold,
    PersonalDataAccess,
    PrivacyNotice,
    Processor,
    RetentionRule,
    RetentionRun,
)


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PrivacyNotice)
class PrivacyNoticeAdmin(admin.ModelAdmin):
    list_display = ["version", "effective_at", "is_current"]


@admin.register(ConsentRecord)
class ConsentRecordAdmin(ReadOnlyAdmin):
    list_display = ["profile", "purpose", "granted", "notice_version", "at"]
    list_filter = ["purpose", "granted"]


@admin.register(DataRequest)
class DataRequestAdmin(ReadOnlyAdmin):
    list_display = ["kind", "status", "profile", "due_at", "handled_by"]
    list_filter = ["kind", "status"]


@admin.register(LegalHold)
class LegalHoldAdmin(ReadOnlyAdmin):
    list_display = ["profile", "case", "reason", "placed_at", "release_after", "released_at"]


@admin.register(RetentionRule)
class RetentionRuleAdmin(admin.ModelAdmin):
    list_display = ["key", "keep_days", "action", "is_active"]


@admin.register(RetentionRun)
class RetentionRunAdmin(ReadOnlyAdmin):
    list_display = ["rule", "started_at", "affected", "dry_run", "duration_ms"]


@admin.register(Breach)
class BreachAdmin(ReadOnlyAdmin):
    list_display = ["detected_at", "severity", "status", "affected_count", "owner"]


@admin.register(PersonalDataAccess)
class PersonalDataAccessAdmin(ReadOnlyAdmin):
    list_display = ["account", "profile", "case", "page", "reason_code", "at"]


admin.site.register(Processor)
