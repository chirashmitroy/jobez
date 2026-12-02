from apps.billing.models import Subscription, Tier
from apps.billing.selectors import active_subscription
from apps.users.models import Profile


def locked_plan_subscription(profile: Profile) -> Subscription | None:
    subscription = active_subscription(profile)
    if subscription is None or subscription.plan.tier != Tier.INSURED_PLUS:
        return None
    return Subscription.objects.select_for_update().select_related("plan").get(pk=subscription.pk)


def quota_left(subscription: Subscription | None, used_by_plan: int, quota_field: str) -> bool:
    if subscription is None:
        return False
    return used_by_plan < getattr(subscription.plan, quota_field)
