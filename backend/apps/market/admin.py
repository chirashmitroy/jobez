from django.contrib import admin

from apps.market.models import (
    Industry,
    ProfileSkill,
    Project,
    ProjectRequirement,
    ProjectType,
    SavedSearch,
    Skill,
)


class RequirementInline(admin.TabularInline):
    model = ProjectRequirement
    extra = 0


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "owner", "status", "is_hidden", "applicant_count", "created_at"]
    list_filter = ["status", "is_hidden", "work_mode"]
    search_fields = ["title"]
    inlines = [RequirementInline]
    readonly_fields = ["applicant_count"]


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ["name", "category", "is_technical"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ["name"]}


@admin.register(ProjectType)
class ProjectTypeAdmin(admin.ModelAdmin):
    prepopulated_fields = {"slug": ["name"]}


@admin.register(Industry)
class IndustryAdmin(admin.ModelAdmin):
    prepopulated_fields = {"slug": ["name"]}


admin.site.register(ProfileSkill)
admin.site.register(SavedSearch)
