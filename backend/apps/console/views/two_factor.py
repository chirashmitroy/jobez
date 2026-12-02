from django import forms
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.contrib.auth.signals import user_login_failed
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.views import View
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.core.audit import append_audit

DEVICE_NAME = "console"


class TokenForm(forms.Form):
    token = forms.RegexField(regex=r"^\d{6}$", max_length=6, label="6-digit code")


def device_for(user) -> TOTPDevice:
    confirmed = TOTPDevice.objects.filter(user=user, confirmed=True).first()
    if confirmed:
        return confirmed
    device, _ = TOTPDevice.objects.get_or_create(user=user, name=DEVICE_NAME, confirmed=False)
    return device


class TwoFactorView(View):
    admin_site = None

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if not (user.is_authenticated and user.is_staff and user.is_active):
            return redirect(f"{reverse('admin:login')}?{REDIRECT_FIELD_NAME}={request.path}")
        if user.is_verified():
            return redirect(reverse("admin:console_dashboard"))
        return super().dispatch(request, *args, **kwargs)

    def render(self, request, form, device):
        context = {
            **self.admin_site.each_context(request),
            "title": "Two-factor sign-in",
            "form": form,
            "setup": not device.confirmed,
            "secret": device.bin_key.hex() if not device.confirmed else "",
            "config_url": device.config_url if not device.confirmed else "",
        }
        return TemplateResponse(request, "console/two_factor.html", context)

    def get(self, request):
        return self.render(request, TokenForm(), device_for(request.user))

    def post(self, request):
        device = device_for(request.user)
        form = TokenForm(request.POST)
        if form.is_valid() and device.verify_token(form.cleaned_data["token"]):
            if not device.confirmed:
                device.confirmed = True
                device.save(update_fields=["confirmed"])
                append_audit("staff", request.user, "console.2fa_enrolled", request.user, {})
            otp_login(request, device)
            return redirect(reverse("admin:console_dashboard"))
        user_login_failed.send(sender=__name__, credentials={"username": request.user.email}, request=request)
        form.add_error(None, "That code did not match. Try again.")
        return self.render(request, form, device)
