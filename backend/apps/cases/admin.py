from django.contrib import admin

from apps.cases.models import (
    Case,
    CaseAccess,
    CaseEvent,
    CaseEvidence,
    CaseLink,
    CaseSnapshot,
    CaseStatement,
    ClaimAssessment,
    CybercellAgency,
    CybercellOfficer,
    CybercellReferral,
    Payout,
)


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request, obj=None):
        return False


class StatementInline(ReadOnlyInline):
    model = CaseStatement
    fields = ["author", "visibility", "body", "created_at"]
    readonly_fields = fields


class EvidenceInline(ReadOnlyInline):
    model = CaseEvidence
    fields = ["source", "kind", "file_name", "link", "transaction_ref", "sha256", "visibility", "withdrawn"]
    readonly_fields = fields


class EventInline(ReadOnlyInline):
    model = CaseEvent
    fields = ["kind", "actor", "data", "visibility", "created_at"]
    readonly_fields = fields


@admin.register(Case)
class CaseAdmin(admin.ModelAdmin):
    list_display = [
        "number",
        "kind",
        "status",
        "priority",
        "complainant",
        "respondent",
        "assigned_to",
        "sla_due_at",
    ]
    list_filter = ["kind", "status", "priority"]
    search_fields = ["number"]
    readonly_fields = [
        "number",
        "kind",
        "status",
        "complainant",
        "respondent",
        "project",
        "application",
        "outcome",
        "decided_by",
        "decided_at",
        "legal_hold",
    ]
    inlines = [StatementInline, EvidenceInline, EventInline]


@admin.register(CaseSnapshot)
class CaseSnapshotAdmin(admin.ModelAdmin):
    list_display = ["case", "taken_at", "sha256", "purged"]

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register(CaseLink)
admin.site.register(CaseAccess)


@admin.register(ClaimAssessment)
class ClaimAssessmentAdmin(admin.ModelAdmin):
    list_display = ["case", "recommended_percent", "approved_percent", "approved_amount", "proposed_outcome"]

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Payout)
class PayoutAdmin(admin.ModelAdmin):
    list_display = ["case", "profile", "amount", "status", "paid_at"]
    list_filter = ["status"]
    fields = [
        "case",
        "profile",
        "amount",
        "status",
        "gateway_payout_id",
        "approved_by",
        "second_approved_by",
        "paid_at",
    ]
    readonly_fields = fields

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(CybercellAgency)
class CybercellAgencyAdmin(admin.ModelAdmin):
    list_display = ["name", "state", "contact_email", "is_active"]


@admin.register(CybercellOfficer)
class CybercellOfficerAdmin(admin.ModelAdmin):
    list_display = ["account", "agency", "expires_at"]
    readonly_fields = ["account", "agency"]


@admin.register(CybercellReferral)
class CybercellReferralAdmin(admin.ModelAdmin):
    list_display = ["case", "agency", "officer", "referred_at", "access_expires_at", "revoked_at"]
    fields = [
        "case",
        "agency",
        "officer",
        "complaint_number",
        "fir_number",
        "pack_sha256",
        "access_expires_at",
    ]
    readonly_fields = fields

    def has_change_permission(self, request, obj=None):
        return False
