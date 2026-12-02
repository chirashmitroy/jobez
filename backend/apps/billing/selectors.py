from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from apps.billing.models import (
    INSURED_TIERS,
    CreditNote,
    Invoice,
    Plan,
    Product,
    Purchase,
    Refund,
    Subscription,
)
from apps.users.models import Profile

PLAN_CACHE_SECONDS = 60


def plan_cache_key(profile_id: int) -> str:
    return f"plan_status:{profile_id}"


def product_subscriptions(profile: Profile, product: str = Product.MARKETPLACE, workspace_ref: str = ""):
    subscriptions = Subscription.objects.filter(profile=profile, plan__product=product)
    if product == Product.WORKEZ:
        subscriptions = subscriptions.filter(workspace_ref=workspace_ref)
    return subscriptions


def active_subscription(
    profile: Profile, product: str = Product.MARKETPLACE, workspace_ref: str = ""
) -> Subscription | None:
    now = timezone.now()
    return (
        product_subscriptions(profile, product, workspace_ref)
        .select_related("plan")
        .filter(status=Subscription.Status.ACTIVE, starts_at__lte=now, ends_at__gt=now)
        .order_by("-ends_at")
        .first()
    )


def plan_status(profile: Profile) -> dict:
    key = plan_cache_key(profile.pk)
    status = cache.get(key)
    if status is None:
        subscription = active_subscription(profile)
        status = {
            "active": subscription is not None,
            "tier": subscription.plan.tier if subscription else None,
            "ends_at": subscription.ends_at.isoformat() if subscription else None,
        }
        cache.set(key, status, PLAN_CACHE_SECONDS)
    return status


def has_active_plan(profile: Profile) -> bool:
    return plan_status(profile)["active"]


def latest_paid_end(profile: Profile, product: str = Product.MARKETPLACE, workspace_ref: str = ""):
    latest = (
        product_subscriptions(profile, product, workspace_ref)
        .filter(status=Subscription.Status.ACTIVE, ends_at__gt=timezone.now())
        .order_by("-ends_at")
        .values_list("ends_at", flat=True)
        .first()
    )
    return latest


def billing_session_status(profile: Profile) -> dict:
    return {"has_active_plan": has_active_plan(profile)}


def active_plans(product: str = Product.MARKETPLACE):
    return Plan.objects.filter(is_active=True, product=product).order_by("tier", "duration_months")


def subscriptions_of(profile: Profile):
    return Subscription.objects.filter(profile=profile).select_related("plan").order_by("-created_at")


def purchases_of(profile: Profile):
    return Purchase.objects.filter(profile=profile).order_by("-created_at")


def in_grace(profile: Profile) -> bool:
    now = timezone.now()
    return Subscription.objects.filter(
        profile=profile,
        plan__product=Product.MARKETPLACE,
        status=Subscription.Status.ACTIVE,
        ends_at__lte=now,
        ends_at__gt=now - timedelta(days=settings.GRACE_DAYS),
    ).exists()


def insured_subscriptions_on(profile: Profile, day):
    return Subscription.objects.filter(
        profile=profile,
        plan__tier__in=INSURED_TIERS,
        status__in=[Subscription.Status.ACTIVE, Subscription.Status.CANCELLED],
        starts_at__date__lte=day,
        ends_at__date__gte=day,
    ).exclude(cancel_reason__in=["CHARGEBACK", "REFUNDED", "BANNED"])


def insured_coverage_on(profile: Profile, day) -> bool:
    if not profile.kyc_verified or profile.kyc_verified_at is None or profile.kyc_verified_at.date() > day:
        return False
    return insured_subscriptions_on(profile, day).exists()


def invoices_of(profile: Profile):
    return Invoice.objects.filter(profile=profile).order_by("-issued_at")


def credit_notes_of(profile: Profile):
    return (
        CreditNote.objects.filter(invoice__profile=profile).select_related("invoice").order_by("-issued_at")
    )


def refunds_of(profile: Profile):
    return Refund.objects.filter(payment__profile=profile).select_related("payment").order_by("-created_at")
