from django.contrib import admin

from apps.ranking.config import forget_configs
from apps.ranking.models import ApplicationScore, PenaltyEvent, ProfileStats, RankingConfig


@admin.register(RankingConfig)
class RankingConfigAdmin(admin.ModelAdmin):
    list_display = ["id", "project_type", "version", "is_active", "updated_at"]

    def save_model(self, request, obj, form, change):
        if change:
            obj.version += 1
        super().save_model(request, obj, form, change)
        forget_configs()


@admin.register(ProfileStats)
class ProfileStatsAdmin(admin.ModelAdmin):
    list_display = [
        "profile",
        "completed_count",
        "review_count",
        "penalty_points",
        "credibility",
        "ring_flagged",
    ]

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ApplicationScore)
class ApplicationScoreAdmin(admin.ModelAdmin):
    list_display = ["application", "project", "final_score", "eligible", "is_open", "is_rising"]

    def has_change_permission(self, request, obj=None):
        return False


admin.site.register(PenaltyEvent)
