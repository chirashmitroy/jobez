import json
import time
from datetime import timedelta

import requests
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.utils import timezone

from apps.billing.models import Product, Purchase, Subscription
from apps.interactions.models import Application
from apps.workez_bridge.models import OutboundEvent
from apps.workez_bridge.selectors import workspace_state
from apps.workez_bridge.signing import event_signature

REQUEST_TIMEOUT_SECONDS = 10
MAX_ATTEMPTS = 8
BACKOFF_SECONDS = (30, 60, 300, 900, 1800, 3600, 7200)
STALE_AFTER_MINUTES = 30


def queue_event(kind: str, workspace_ref: str, subject_id: int) -> OutboundEvent | None:
    if not settings.WORKEZ_WEBHOOK_URL or not workspace_ref:
        return None
    return OutboundEvent.objects.create(kind=kind, workspace_ref=workspace_ref, subject_id=subject_id)


def purchase_data(purchase_id: int) -> dict:
    purchase = Purchase.objects.get(pk=purchase_id)
    return {"purchase_id": purchase.pk, "quote_ref": purchase.external_ref, "amount": purchase.amount}


def application_data(application_id: int) -> dict:
    application = Application.objects.select_related("project").get(pk=application_id)
    return {
        "application_id": application.pk,
        "client_profile_id": application.project.owner_id,
        "provider_profile_id": application.applicant_id,
        "project_title": application.project.title,
    }


def event_data(event: OutboundEvent) -> dict:
    if event.kind == "plugin_purchase.paid":
        return purchase_data(event.subject_id)
    if event.kind == "marketplace.application_accepted":
        return application_data(event.subject_id)
    return {"subscription": workspace_state(event.workspace_ref)}


def event_body(event: OutboundEvent) -> bytes:
    payload = {
        "id": str(event.event_id),
        "type": event.kind,
        "created_at": event.created_at,
        "workspace_ref": event.workspace_ref,
        "data": event_data(event),
    }
    return json.dumps(payload, cls=DjangoJSONEncoder).encode()


def signed_headers(event: OutboundEvent, body: bytes) -> dict:
    timestamp = str(int(time.time()))
    return {
        "Content-Type": "application/json",
        "X-FMC-Event-Id": str(event.event_id),
        "X-FMC-Timestamp": timestamp,
        "X-FMC-Signature": event_signature(settings.WORKEZ_WEBHOOK_SECRET, timestamp, body),
    }


def post_event(event: OutboundEvent) -> str:
    body = event_body(event)
    try:
        response = requests.post(
            settings.WORKEZ_WEBHOOK_URL,
            data=body,
            headers=signed_headers(event, body),
            timeout=REQUEST_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
    except requests.RequestException as error:
        return type(error).__name__
    return "" if response.ok else f"HTTP {response.status_code}"


def deliver_event(event_id: int) -> int | None:
    event = OutboundEvent.objects.filter(pk=event_id, status=OutboundEvent.Status.PENDING).first()
    if event is None:
        return None
    error = post_event(event)
    event.attempts += 1
    event.last_error = error
    if not error:
        event.status = OutboundEvent.Status.SENT
        event.sent_at = timezone.now()
    elif event.attempts >= MAX_ATTEMPTS:
        event.status = OutboundEvent.Status.FAILED
    event.save(update_fields=["attempts", "last_error", "status", "sent_at", "updated_at"])
    if event.status == OutboundEvent.Status.PENDING:
        return BACKOFF_SECONDS[min(event.attempts, len(BACKOFF_SECONDS)) - 1]
    return None


def stale_event_ids() -> list:
    cutoff = timezone.now() - timedelta(minutes=STALE_AFTER_MINUTES)
    return list(
        OutboundEvent.objects.filter(status=OutboundEvent.Status.PENDING, updated_at__lt=cutoff).values_list(
            "pk", flat=True
        )
    )


def announce_expiries() -> list:
    with transaction.atomic():
        due = list(
            Subscription.objects.select_for_update(skip_locked=True)
            .filter(
                plan__product=Product.WORKEZ,
                status=Subscription.Status.ACTIVE,
                ends_at__lte=timezone.now(),
                expiry_announced_at__isnull=True,
            )
            .values_list("pk", "workspace_ref")
        )
        Subscription.objects.filter(pk__in=[pk for pk, _ in due]).update(expiry_announced_at=timezone.now())
        events = [queue_event("subscription.expired", ref, subscription_id) for subscription_id, ref in due]
    return [event for event in events if event]
