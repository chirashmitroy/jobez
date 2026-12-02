from django.utils import timezone

from apps.core.exceptions import RuleBroken
from apps.core.providers import get_provider
from apps.core.realtime import push_to_group
from apps.notifications.models import Channel, Notification, NotificationDelivery
from apps.notifications.presence import has_open_socket, notification_payload, user_group

SMS_RETRY_MINUTES = (1, 5, 15)
MAX_SMS_ATTEMPTS = 3


def send_sms(delivery: NotificationDelivery, phone: str, text: str) -> None:
    delivery.attempts += 1
    try:
        delivery.provider_ref = str(get_provider("SMS_PROVIDER_CLASS").send(phone, text))[:80]
        delivery.status = NotificationDelivery.Status.SENT
        delivery.sent_at = timezone.now()
        delivery.error = ""
    except RuleBroken as error:
        delivery.status = NotificationDelivery.Status.FAILED
        delivery.error = error.message[:200]
    delivery.save()


def deliver_now(notification: Notification, deliveries: list, sms_text: str) -> None:
    phone = notification.data.get("phone") or notification.recipient.phone
    for delivery in deliveries:
        if (
            delivery.channel == Channel.SMS
            and delivery.status == NotificationDelivery.Status.QUEUED
            and phone
        ):
            send_sms(delivery, phone, sms_text)


def deliver_realtime(delivery: NotificationDelivery) -> None:
    notification = delivery.notification
    push_to_group(user_group(notification.recipient_id), "notification", notification_payload(notification))
    delivery.attempts += 1
    delivery.sent_at = timezone.now()
    if has_open_socket(notification.recipient_id):
        delivery.status = NotificationDelivery.Status.DELIVERED
        delivery.delivered_at = delivery.sent_at
    else:
        delivery.status = NotificationDelivery.Status.SENT
    delivery.save()


def deliver_queued(notification_id: int) -> list:
    retry_ids = []
    queued = NotificationDelivery.objects.select_related("notification__recipient").filter(
        notification_id=notification_id, status=NotificationDelivery.Status.QUEUED
    )
    for delivery in queued:
        if delivery.channel == Channel.REALTIME:
            deliver_realtime(delivery)
        elif delivery.channel == Channel.SMS:
            notification = delivery.notification
            phone = notification.data.get("phone") or notification.recipient.phone
            send_sms(delivery, phone, notification.body)
            if delivery.status == NotificationDelivery.Status.FAILED and delivery.attempts < MAX_SMS_ATTEMPTS:
                retry_ids.append(delivery.pk)
    return retry_ids


def requeue(delivery_id: int) -> None:
    NotificationDelivery.objects.filter(pk=delivery_id, status=NotificationDelivery.Status.FAILED).update(
        status=NotificationDelivery.Status.QUEUED
    )


def record_sms_report(provider_ref: str, status: str) -> int:
    final = (
        NotificationDelivery.Status.DELIVERED if status == "delivered" else NotificationDelivery.Status.FAILED
    )
    return NotificationDelivery.objects.filter(
        channel=Channel.SMS, provider_ref=provider_ref, status=NotificationDelivery.Status.SENT
    ).update(
        status=final, delivered_at=timezone.now() if final == NotificationDelivery.Status.DELIVERED else None
    )
