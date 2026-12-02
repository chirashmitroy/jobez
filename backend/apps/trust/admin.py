from django import forms
from django.contrib import admin

from apps.trust.models import (
    Appeal,
    DeviceSighting,
    Flag,
    Report,
    RiskAssessment,
    RiskRule,
    Strike,
    TrackRecord,
)
from apps.trust.scoring import pattern_is_safe
from apps.trust.selectors import forget_rules


class RiskRuleForm(forms.ModelForm):
    class Meta:
        model = RiskRule
        fields = ["kind", "pattern", "is_regex", "points", "is_active"]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("is_regex") and not pattern_is_safe(cleaned.get("pattern", "")):
            raise forms.ValidationError("Use a short, simple regular expression without nested repeats.")
        return cleaned


@admin.register(RiskRule)
class RiskRuleAdmin(admin.ModelAdmin):
    form = RiskRuleForm
    list_display = ["kind", "pattern", "is_regex", "points", "is_active"]
    list_filter = ["kind", "is_active"]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        forget_rules()


@admin.register(RiskAssessment)
class RiskAssessmentAdmin(admin.ModelAdmin):
    list_display = ["id", "content_type", "object_id", "author", "score", "decision", "final_decision"]
    list_filter = ["decision", "content_type"]
    readonly_fields = ["content_type", "object_id", "author", "score", "decision", "reasons"]


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ["id", "reason", "target_profile", "status", "priority", "created_at"]
    list_filter = ["status", "reason"]
    ordering = ["-priority", "created_at"]


@admin.register(Flag)
class FlagAdmin(admin.ModelAdmin):
    list_display = ["id", "kind", "profile", "status", "created_at"]
    list_filter = ["status", "kind"]


@admin.register(Strike)
class StrikeAdmin(admin.ModelAdmin):
    list_display = ["id", "profile", "level", "is_active", "expires_at"]
    list_filter = ["level", "is_active"]
    readonly_fields = ["profile", "level", "reason", "report", "issued_by", "expires_at"]


admin.site.register(Appeal)
admin.site.register(DeviceSighting)
admin.site.register(TrackRecord)
