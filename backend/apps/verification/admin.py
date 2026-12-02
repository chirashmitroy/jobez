from django.contrib import admin, messages

from apps.core.exceptions import RuleBroken
from apps.verification.models import CaseEvidence, Credential, SkillAssessment, VerificationCase
from apps.verification.services.cases import assign_case, decide_case
from apps.verification.services.credentials import revoke_credential

CHECKLISTS = {
    "DEGREE": [
        "Registrar or issuer confirmation received",
        "Name and year match the KYC name",
        "Document matches the issuer's format",
    ],
    "CERTIFICATE": [
        "Issuer confirmation received",
        "Name matches the KYC name",
        "Certificate number checked with issuer",
    ],
    "PROJECT": [
        "Past client confirmed by reference email",
        "Live link or repository ownership checked",
        "Invoice or contract cross-checked if uploaded",
    ],
}


class CaseEvidenceInline(admin.TabularInline):
    model = CaseEvidence
    extra = 0
    can_delete = False
    readonly_fields = ["added_by", "note", "file", "scan_status", "created_at"]

    def has_change_permission(self, request, obj=None):
        return False


def run_for_each(modeladmin, request, queryset, action):
    for case in queryset.select_related("credential__profile"):
        try:
            action(case)
        except RuleBroken as error:
            modeladmin.message_user(request, f"Case {case.pk}: {error.message}", messages.WARNING)


@admin.register(VerificationCase)
class VerificationCaseAdmin(admin.ModelAdmin):
    list_display = ["id", "credential", "method", "status", "funding", "assigned_to", "created_at"]
    list_filter = ["status", "method", "funding"]
    readonly_fields = [
        "credential",
        "method",
        "status",
        "funding",
        "purchase",
        "subscription",
        "decided_at",
        "checklist",
    ]
    fields = [
        "credential",
        "method",
        "status",
        "funding",
        "assigned_to",
        "checklist",
        "outcome_note",
        "decided_at",
    ]
    inlines = [CaseEvidenceInline]
    actions = ["assign_to_me", "mark_verified", "mark_rejected", "mark_rejected_forgery", "mark_inconclusive"]

    @admin.display(description="Checklist")
    def checklist(self, obj):
        return " • ".join(CHECKLISTS.get(obj.credential.kind, []))

    @admin.action(description="Assign to me")
    def assign_to_me(self, request, queryset):
        run_for_each(self, request, queryset, lambda case: assign_case(case, request.user))

    @admin.action(description="Decide: verified")
    def mark_verified(self, request, queryset):
        run_for_each(
            self,
            request,
            queryset,
            lambda case: decide_case(case, "VERIFIED", case.outcome_note, request.user),
        )

    @admin.action(description="Decide: rejected")
    def mark_rejected(self, request, queryset):
        run_for_each(
            self,
            request,
            queryset,
            lambda case: decide_case(case, "REJECTED", case.outcome_note, request.user),
        )

    @admin.action(description="Decide: rejected, suspected forgery")
    def mark_rejected_forgery(self, request, queryset):
        run_for_each(
            self,
            request,
            queryset,
            lambda case: decide_case(case, "REJECTED", case.outcome_note, request.user, True),
        )

    @admin.action(description="Decide: inconclusive")
    def mark_inconclusive(self, request, queryset):
        run_for_each(
            self,
            request,
            queryset,
            lambda case: decide_case(case, "INCONCLUSIVE", case.outcome_note, request.user),
        )


@admin.register(Credential)
class CredentialAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "profile", "kind", "level", "badge", "verified_at", "revoked_at"]
    list_filter = ["level", "badge", "kind"]
    readonly_fields = ["profile", "level", "badge", "verified_at", "revoked_at", "external_ref"]
    actions = ["revoke"]

    @admin.action(description="Revoke verification")
    def revoke(self, request, queryset):
        for credential in queryset:
            revoke_credential(credential, request.user, "Revoked by staff")


@admin.register(SkillAssessment)
class SkillAssessmentAdmin(admin.ModelAdmin):
    list_display = ["id", "profile", "skill", "status", "score", "passed", "valid_until"]
    list_filter = ["status", "passed"]
