from django.contrib import admin

from apps.interactions.models import Application, ProjectPass, Review


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ["id", "project", "applicant", "status", "outcome", "is_hidden", "created_at"]
    list_filter = ["status", "outcome", "is_hidden"]
    readonly_fields = ["project", "applicant", "status", "decided_at", "outcome", "outcome_at"]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["id", "project", "reviewer", "reviewee", "rating", "created_at"]
    readonly_fields = ["project", "reviewer", "reviewee", "rating", "comment", "reviewer_credibility"]

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.register(ProjectPass)
