import requests
from celery import shared_task

from apps.sandbox.models import SandboxWebhookDelivery
from apps.sandbox.webhooks import BACKOFF_SECONDS, MAX_ATTEMPTS, signed_headers, target_url

REQUEST_TIMEOUT_SECONDS = 10


@shared_task(queue="default")
def deliver_webhook(delivery_id):
    delivery = SandboxWebhookDelivery.objects.filter(pk=delivery_id).first()
    if delivery is None or delivery.status == "delivered":
        return None
    delivery.attempts += 1
    try:
        response = requests.post(
            target_url(delivery.target),
            data=delivery.body.encode(),
            headers=signed_headers(delivery),
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        delivery.response_code = response.status_code
        delivery.status = "delivered" if response.ok else "failed"
    except requests.RequestException:
        delivery.status = "failed"
    delivery.save(update_fields=["attempts", "response_code", "status"])
    if delivery.status == "failed" and delivery.attempts < MAX_ATTEMPTS:
        deliver_webhook.apply_async((delivery.pk,), countdown=BACKOFF_SECONDS[delivery.attempts - 1])
    return delivery.status
