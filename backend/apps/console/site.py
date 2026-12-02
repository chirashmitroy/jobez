from django.contrib import admin
from django.shortcuts import redirect
from django.urls import path, reverse

from apps.console.urls import console_urls
from apps.console.views.two_factor import TwoFactorView


class ConsoleSite(admin.AdminSite):
    site_header = "JobEz console"
    site_title = "FMC console"
    index_title = "Console"

    def has_permission(self, request):
        user = request.user
        return bool(user.is_active and user.is_staff and user.is_verified())

    def login(self, request, extra_context=None):
        user = request.user
        if user.is_authenticated and user.is_staff and not user.is_verified():
            return redirect(reverse("admin:console_two_factor"))
        return super().login(request, extra_context)

    def index(self, request, extra_context=None):
        return redirect(reverse("admin:console_dashboard"))

    def get_urls(self):
        two_factor = path("console/2fa/", TwoFactorView.as_view(admin_site=self), name="console_two_factor")
        return [two_factor, *console_urls(self), *super().get_urls()]
