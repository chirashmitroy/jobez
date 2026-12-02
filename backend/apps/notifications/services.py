from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.notifications.delivery import deliver_now
from apps.notifications.models import Channel, Notification, NotificationDelivery, NotificationTemplate
from apps.notifications.preferences import channel_allowed
from apps.notifications.presence import user_group
from apps.notifications.rendering import load_template, render
from apps.notifications.tasks import deliver_notification
from apps.users.models import Profile

__all__ = ["mark_read", "notify", "resend", "user_group"]


def schedule_delivery(notification: Notification) -> None:
    transaction.on_commit(lambda: deliver_notification.delay(notification.pk))


def delivery_rows(notification: Notification, template: NotificationTemplate, recipient: Profile) -> list:
    rows = []
    for channel in template.channels:
        if channel == Channel.IN_APP:
            status, sent_at = NotificationDelivery.Status.SENT, timezone.now()
        elif channel_allowed(recipient, template, channel):
            status, sent_at = NotificationDelivery.Status.QUEUED, None
        else:
            status, sent_at = NotificationDelivery.Status.SKIPPED_MUTED, None
        rows.append(
            NotificationDelivery(notification=notification, channel=channel, status=status, sent_at=sent_at)
        )
    return NotificationDelivery.objects.bulk_create(rows)


def notify(
    recipient: Profile,
    template_key: str,
    context: dict | None = None,
    data: dict | None = None,
    dedupe_key=None,
    sms_text: str | None = None,
) -> Notification | None:
    template = load_template(template_key)
    context = context or {}
    try:
        with transaction.atomic():
            notification = Notification.objects.create(
                recipient=recipient,
                template=template,
                template_key=template_key,
                category=template.category,
                title=render(template.title_template, context)[:150],
                body=render(template.body_template, context)[:2000],
                data=data or {},
                dedupe_key=dedupe_key or "",
            )
            deliveries = delivery_rows(notification, template, recipient)
    except IntegrityError:
        return None
    if sms_text is not None:
        deliver_now(notification, deliveries, sms_text)
    schedule_delivery(notification)
    return notification


def mark_read(recipient: Profile, ids: list | None) -> int:
    unread = Notification.objects.filter(recipient=recipient, is_read=False)
    if ids is not None:
        unread = unread.filter(pk__in=ids)
    now = timezone.now()
    notification_ids = list(unread.values_list("pk", flat=True))
    NotificationDelivery.objects.filter(notification_id__in=notification_ids, channel=Channel.IN_APP).update(
        status=NotificationDelivery.Status.READ, delivered_at=now
    )
    return Notification.objects.filter(pk__in=notification_ids).update(is_read=True, read_at=now)


def resend(notification: Notification, channel: str, staff) -> NotificationDelivery:
    with transaction.atomic():
        delivery = NotificationDelivery.objects.create(notification=notification, channel=channel)
        append_audit("notifications", staff, "notification.resent", notification, {"channel": channel})
    schedule_delivery(notification)
    return delivery
