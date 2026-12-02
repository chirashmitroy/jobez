import json

from django.conf import settings
from rest_framework.test import APIClient

from apps.core.signing import signature_for


def post_event(payload):
    body = json.dumps(payload).encode()
    return APIClient().post(
        "/api/billing/webhook/",
        data=body,
        content_type="application/json",
        HTTP_X_DUMMY_SIGNATURE=signature_for(body, settings.PAYMENT_WEBHOOK_SECRET),
    )


def pay(order_id, event_id, payment_id=None, fingerprint=""):
    return post_event(
        {
            "event_id": event_id,
            "order_id": order_id,
            "status": "paid",
            "payment_id": payment_id or f"pay_{event_id}",
            "fingerprint": fingerprint,
            "entity": {"method": "upi"},
        }
    )


def refund_processed(gateway_refund_id, event_id):
    return post_event(
        {"event_id": event_id, "event": "refund.processed", "entity": {"id": gateway_refund_id}}
    )
