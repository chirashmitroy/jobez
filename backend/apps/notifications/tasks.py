from celery import shared_task

from apps.notifications.broadcasts import send_due_broadcasts
from apps.notifications.delivery import SMS_RETRY_MINUTES, deliver_queued, requeue
from apps.notifications.models import NotificationDelivery


@shared_task(queue="default")
def deliver_notification(notification_id):
    for delivery_id in deliver_queued(notification_id):
        attempts = NotificationDelivery.objects.get(pk=delivery_id).attempts
        retry_sms.apply_async((delivery_id, notification_id), countdown=60 * SMS_RETRY_MINUTES[attempts - 1])


@shared_task(queue="default")
def retry_sms(delivery_id, notification_id):
    requeue(delivery_id)
    deliver_notification(notification_id)


@shared_task(queue="alerts")
def send_due_broadcasts_task():
    return send_due_broadcasts()
