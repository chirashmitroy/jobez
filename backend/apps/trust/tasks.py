from celery import shared_task

from apps.billing.models import Purchase, Subscription
from apps.trust.services.devices import detect_shared_devices, detect_shared_payments
from apps.trust.services.strikes import expire_strikes


@shared_task(queue="trust")
def detect_shared_devices_task():
    return detect_shared_devices() + detect_shared_payments(
        [Subscription.objects.all(), Purchase.objects.all()]
    )


@shared_task(queue="trust")
def expire_strikes_task():
    return expire_strikes()
