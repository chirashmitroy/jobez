from django.conf import settings
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from apps.sandbox import models
from apps.sandbox.services import replay_webhook

SECRET_SETTINGS = (
    "PAYMENT_WEBHOOK_SECRET",
    "PAYOUT_WEBHOOK_SECRET",
    "ASSESSMENT_WEBHOOK_SECRET",
    "SMS_WEBHOOK_SECRET",
)
RESET_MODELS = (
    models.SandboxWebhookDelivery,
    models.SandboxRefund,
    models.SandboxPayment,
    models.SandboxOrder,
    models.SandboxPayout,
    models.SandboxDigilockerRequest,
    models.SandboxKycSession,
    models.SandboxSms,
    models.SandboxTest,
)


def mask(value: str) -> str:
    return f"{value[:4]}…{value[-2:]}" if len(value) > 8 else "••••"


def index(request):
    secrets = [(name, mask(getattr(settings, name))) for name in SECRET_SETTINGS]
    return render(request, "sandbox/index.html", {"secrets": secrets})


@require_POST
def reset(request):
    with transaction.atomic():
        for model in RESET_MODELS:
            model.objects.all().delete()
    return HttpResponseRedirect("/sandbox/")


@require_POST
def replay(request, delivery_id):
    delivery = get_object_or_404(models.SandboxWebhookDelivery, pk=delivery_id)
    replay_webhook(delivery)
    return HttpResponseRedirect(
        request.POST.get("next") if request.POST.get("next", "").startswith("/sandbox/") else "/sandbox/"
    )
