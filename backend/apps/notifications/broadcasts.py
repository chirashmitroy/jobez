from django.db import transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.notifications.models import Broadcast, Channel, Notification, NotificationDelivery
from apps.notifications.rendering import load_template
from apps.users.models import Profile

CHUNK_SIZE = 1000
BROADCAST_TEMPLATE = "announcement.broadcast"


def create_broadcast(staff, data: dict) -> Broadcast:
    with transaction.atomic():
        broadcast = Broadcast.objects.create(created_by=staff, **data)
        append_audit("notifications", staff, "broadcast.created", broadcast, {"segment": broadcast.segment})
    return broadcast


def approve_broadcast(broadcast: Broadcast, staff) -> Broadcast:
    if broadcast.created_by_id == staff.pk:
        raise NotAllowed("A different staff member must approve this broadcast.")
    if broadcast.status != Broadcast.Status.DRAFT:
        raise RuleBroken("Only draft broadcasts can be approved.")
    with transaction.atomic():
        broadcast.status = Broadcast.Status.APPROVED
        broadcast.approved_by = staff
        broadcast.scheduled_at = broadcast.scheduled_at or timezone.now()
        broadcast.save(update_fields=["status", "approved_by", "scheduled_at", "updated_at"])
        append_audit("notifications", staff, "broadcast.approved", broadcast, {})
    return broadcast


def active_plan_filter(now) -> dict:
    return {
        "subscriptions__status": "ACTIVE",
        "subscriptions__starts_at__lte": now,
        "subscriptions__ends_at__gt": now,
    }


def recipients(broadcast: Broadcast):
    now = timezone.now()
    profiles = Profile.objects.filter(account__is_active=True)
    if broadcast.segment == Broadcast.Segment.PLAN_TIER:
        profiles = profiles.filter(
            **active_plan_filter(now), subscriptions__plan__tier=broadcast.segment_value
        )
    elif broadcast.segment == Broadcast.Segment.HAS_ACTIVE_PLAN:
        profiles = profiles.filter(**active_plan_filter(now))
    elif broadcast.segment == Broadcast.Segment.NO_ACTIVE_PLAN:
        profiles = profiles.exclude(pk__in=Profile.objects.filter(**active_plan_filter(now)).values("pk"))
    elif broadcast.segment == Broadcast.Segment.CITY:
        profiles = profiles.filter(work_areas__locality__city__iexact=broadcast.segment_value)
    return profiles.distinct().order_by("pk")


def send_chunk(broadcast: Broadcast, profile_ids: list, template) -> int:
    dedupe_key = f"broadcast:{broadcast.pk}"
    already = set(
        Notification.objects.filter(dedupe_key=dedupe_key, recipient_id__in=profile_ids).values_list(
            "recipient_id", flat=True
        )
    )
    fresh = [
        Notification(
            recipient_id=profile_id,
            template=template,
            template_key=template.key,
            category=template.category,
            title=broadcast.title,
            body=broadcast.body,
            dedupe_key=dedupe_key,
            broadcast=broadcast,
        )
        for profile_id in profile_ids
        if profile_id not in already
    ]
    created = Notification.objects.bulk_create(fresh)
    NotificationDelivery.objects.bulk_create(
        NotificationDelivery(
            notification=item,
            channel=Channel.IN_APP,
            status=NotificationDelivery.Status.SENT,
            sent_at=timezone.now(),
        )
        for item in created
    )
    return len(created)


def send_broadcast(broadcast_id: int) -> int:
    with transaction.atomic():
        broadcast = Broadcast.objects.select_for_update().get(pk=broadcast_id)
        if broadcast.status != Broadcast.Status.APPROVED:
            return 0
        broadcast.status = Broadcast.Status.SENDING
        broadcast.save(update_fields=["status", "updated_at"])
    template = load_template(BROADCAST_TEMPLATE)
    ids = recipients(broadcast).values_list("pk", flat=True)
    sent = 0
    chunk = []
    for profile_id in ids.iterator(chunk_size=CHUNK_SIZE):
        chunk.append(profile_id)
        if len(chunk) == CHUNK_SIZE:
            sent += send_chunk(broadcast, chunk, template)
            chunk = []
    if chunk:
        sent += send_chunk(broadcast, chunk, template)
    Broadcast.objects.filter(pk=broadcast_id).update(status=Broadcast.Status.SENT, recipient_count=sent)
    return sent


def send_due_broadcasts() -> int:
    due = Broadcast.objects.filter(status=Broadcast.Status.APPROVED, scheduled_at__lte=timezone.now())
    return sum(send_broadcast(broadcast_id) for broadcast_id in due.values_list("pk", flat=True))
