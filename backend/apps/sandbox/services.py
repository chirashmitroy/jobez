import json
import secrets
import time

from django.db import transaction

from apps.sandbox.models import SandboxWebhookDelivery
from apps.sandbox.tasks import deliver_webhook


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(7)}"


def razorpay_event(event: str, entity_name: str, entity: dict) -> dict:
    return {
        "entity": "event",
        "event": event,
        "payload": {entity_name: {"entity": entity}},
        "created_at": int(time.time()),
    }


def queue_webhook(target: str, event: str, payload: dict, related: str = "", delay_seconds: int = 0):
    delivery = SandboxWebhookDelivery.objects.create(
        target=target, event=event, event_id=new_id("evt"), body=json.dumps(payload), related=related
    )
    transaction.on_commit(lambda: deliver_webhook.apply_async((delivery.pk,), countdown=delay_seconds))
    return delivery


def replay_webhook(delivery: SandboxWebhookDelivery) -> SandboxWebhookDelivery:
    copy = SandboxWebhookDelivery.objects.create(
        target=delivery.target,
        event=delivery.event,
        event_id=delivery.event_id,
        body=delivery.body,
        related=delivery.related,
    )
    transaction.on_commit(lambda: deliver_webhook.delay(copy.pk))
    return copy


def deliveries_for(related_ids) -> list:
    return list(
        SandboxWebhookDelivery.objects.filter(related__in=list(related_ids)).order_by("-created_at")[:200]
    )
