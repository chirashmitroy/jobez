from django.contrib import admin

from apps.users.models import Account, Locality, PortfolioItem, Profile, WorkArea


@admin.register(Account)
class AccountAdmin(admin.ModelAdmin):
    list_display = ["email", "is_active", "is_staff", "date_joined"]
    search_fields = ["email"]
    list_filter = ["is_active", "is_staff"]
    readonly_fields = ["password", "last_login", "date_joined"]
    fields = [
        "email",
        "is_active",
        "is_staff",
        "is_superuser",
        "groups",
        "password",
        "last_login",
        "date_joined",
    ]


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ["id", "first_name", "last_name", "standing", "kyc_status"]
    search_fields = ["first_name", "last_name", "account__email", "phone", "gstin"]
    list_filter = ["standing", "kyc_status"]
    readonly_fields = [
        "account",
        "standing",
        "restricted_until",
        "kyc_status",
        "kyc_verified_at",
        "phone_verified_at",
    ]


@admin.register(Locality)
class LocalityAdmin(admin.ModelAdmin):
    list_display = ["name", "city", "latitude", "longitude", "default_radius_km"]
    search_fields = ["name", "city"]


admin.site.register(WorkArea)
admin.site.register(PortfolioItem)
