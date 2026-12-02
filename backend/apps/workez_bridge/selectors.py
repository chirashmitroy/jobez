from django.utils import timezone

from apps.billing.models import Product, Subscription


def workspace_subscriptions(workspace_ref: str):
    return Subscription.objects.select_related("plan").filter(
        plan__product=Product.WORKEZ, workspace_ref=workspace_ref
    )


def current_subscription(workspace_ref: str) -> Subscription | None:
    now = timezone.now()
    paid = workspace_subscriptions(workspace_ref).exclude(
        status__in=[Subscription.Status.PENDING, Subscription.Status.FAILED]
    )
    running = paid.filter(status=Subscription.Status.ACTIVE, starts_at__lte=now, ends_at__gt=now)
    return running.order_by("-ends_at").first() or paid.order_by("-ends_at").first()


def subscription_status(subscription: Subscription) -> str:
    if subscription.status == Subscription.Status.CANCELLED:
        return "CANCELLED"
    if subscription.status != Subscription.Status.ACTIVE or subscription.ends_at <= timezone.now():
        return "EXPIRED"
    return "ACTIVE"


def workspace_state(workspace_ref: str) -> dict:
    subscription = current_subscription(workspace_ref)
    if subscription is None:
        return {"workspace_ref": workspace_ref, "status": "NONE"}
    plan = subscription.plan
    return {
        "workspace_ref": workspace_ref,
        "owner_profile_id": subscription.profile_id,
        "plan_code": plan.code,
        "status": subscription_status(subscription),
        "ends_at": subscription.ends_at,
        "seats_total": plan.seats_included + subscription.extra_seats,
        "spaces_total": plan.spaces_included + subscription.extra_spaces,
        "storage_gb": plan.storage_gb,
        "staging_enabled": plan.staging_enabled,
    }


def owned_workspace_ref(profile_id: int) -> str:
    now = timezone.now()
    subscription = (
        Subscription.objects.filter(
            profile_id=profile_id,
            plan__product=Product.WORKEZ,
            status=Subscription.Status.ACTIVE,
            starts_at__lte=now,
            ends_at__gt=now,
        )
        .order_by("-ends_at")
        .first()
    )
    return subscription.workspace_ref if subscription else ""
