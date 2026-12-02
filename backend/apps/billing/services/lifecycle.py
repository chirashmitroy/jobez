from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.billing.models import Payment, Purchase, Subscription
from apps.billing.services.subscriptions import announce_changes, forget_plan_status
from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.notifications.services import notify
from apps.users.models import Profile

MAX_EXTENSION_DAYS = 30
REMINDER_DAYS = (7, 3, 1)
ABANDONED_AFTER = timedelta(hours=24)


def cancel_subscription(subscription: Subscription, profile: Profile) -> Subscription:
    if subscription.profile_id != profile.pk or subscription.status != Subscription.Status.ACTIVE:
        raise RuleBroken("Only an active plan can be cancelled.")
    subscription.cancel_requested_at = timezone.now()
    subscription.save(update_fields=["cancel_requested_at", "updated_at"])
    append_audit("billing", profile.account, "subscription.cancel_requested", subscription, {})
    return subscription


def extend_plan(subscription: Subscription, days: int, reason: str, staff) -> Subscription:
    if not 1 <= days <= MAX_EXTENSION_DAYS:
        raise RuleBroken(f"Extensions are between 1 and {MAX_EXTENSION_DAYS} days.")
    if not reason.strip():
        raise RuleBroken("Give a reason for the extension.")
    with transaction.atomic():
        subscription = Subscription.objects.select_for_update().get(pk=subscription.pk)
        subscription.ends_at = subscription.ends_at + timedelta(days=days)
        subscription.save(update_fields=["ends_at", "updated_at"])
        append_audit(
            "billing", staff, "subscription.extended", subscription, {"days": days, "reason": reason}
        )
        forget_plan_status(subscription.profile_id)
    return subscription


def send_renewal_reminders() -> int:
    today = timezone.localdate()
    sent = 0
    for days in REMINDER_DAYS:
        target = today + timedelta(days=days)
        due = Subscription.objects.filter(
            status=Subscription.Status.ACTIVE, cancel_requested_at__isnull=True, ends_at__date=target
        ).select_related("profile", "plan")
        for subscription in due:
            later = Subscription.objects.filter(
                profile=subscription.profile,
                status=Subscription.Status.ACTIVE,
                starts_at__gte=subscription.ends_at,
            ).exists()
            if later:
                continue
            context = {"plan": subscription.plan.display_name, "days": days}
            if notify(
                subscription.profile,
                "billing.renewal_reminder",
                context,
                {},
                f"renewal:{subscription.pk}:{days}",
            ):
                sent += 1
    return sent


def expire_abandoned_checkouts() -> int:
    cutoff = timezone.now() - ABANDONED_AFTER
    expired = Subscription.objects.filter(status=Subscription.Status.PENDING, created_at__lte=cutoff).update(
        status=Subscription.Status.FAILED
    )
    expired += Purchase.objects.filter(status=Purchase.Status.PENDING, created_at__lte=cutoff).update(
        status=Purchase.Status.FAILED
    )
    Payment.objects.filter(status=Payment.Status.CREATED, created_at__lte=cutoff).update(
        status=Payment.Status.FAILED
    )
    return expired


def cancel_for_ban(profile_id: int) -> int:
    active = Subscription.objects.filter(profile_id=profile_id, status=Subscription.Status.ACTIVE)
    subscription_ids = list(active.values_list("pk", flat=True))
    cancelled = active.update(status=Subscription.Status.CANCELLED, cancel_reason="BANNED")
    forget_plan_status(profile_id)
    announce_changes(subscription_ids, "cancelled")
    return cancelled
