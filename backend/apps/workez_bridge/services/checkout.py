import math
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.billing.models import Plan, Product, Purchase
from apps.billing.selectors import active_subscription
from apps.billing.services.subscriptions import start_purchase, start_subscription
from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.users.models import Profile
from apps.workez_bridge.models import WorkezQuote

MAX_EXTRAS_PER_PURCHASE = 100
DAYS_PER_BILLED_MONTH = 30
EXTRA_PRICES = {
    Purchase.Kind.WORKEZ_SEATS: "WORKEZ_SEAT_PRICE_MONTHLY",
    Purchase.Kind.WORKEZ_SPACES: "WORKEZ_SPACE_PRICE_MONTHLY",
}


def buyer(profile_id: int) -> Profile:
    profile = Profile.objects.select_related("account").filter(pk=profile_id).first()
    if profile is None or not profile.account.is_active:
        raise RuleBroken("This account cannot buy right now.")
    return profile


def workez_plan(plan_code: str) -> Plan:
    for plan in Plan.objects.filter(product=Product.WORKEZ, is_active=True):
        if plan.code == plan_code:
            return plan
    raise RuleBroken("This plan is not available.")


def start_plan_checkout(profile: Profile, plan_code: str, workspace_ref: str, coupon_code: str = "") -> dict:
    subscription, checkout = start_subscription(profile, workez_plan(plan_code), coupon_code, workspace_ref)
    return {"subscription_id": subscription.pk, "checkout": checkout}


def months_left(ends_at) -> int:
    days = (ends_at - timezone.now()) / timedelta(days=1)
    return max(1, math.ceil(days / DAYS_PER_BILLED_MONTH))


def start_extras_checkout(profile: Profile, kind: str, workspace_ref: str, quantity: int) -> dict:
    if not 1 <= quantity <= MAX_EXTRAS_PER_PURCHASE:
        raise RuleBroken(f"Buy between 1 and {MAX_EXTRAS_PER_PURCHASE} at a time.")
    subscription = active_subscription(profile, Product.WORKEZ, workspace_ref)
    if subscription is None:
        raise RuleBroken("This workspace has no active plan.")
    unit_price = getattr(settings, EXTRA_PRICES[kind])
    amount = unit_price * quantity * months_left(subscription.ends_at)
    purchase, checkout = start_purchase(
        profile, kind, amount, subscription.pk, workspace_ref=workspace_ref, quantity=quantity
    )
    return {"purchase_id": purchase.pk, "checkout": checkout}


def start_plugin_checkout(profile: Profile, workspace_ref: str, quote_ref: str) -> dict:
    quote = WorkezQuote.objects.filter(
        quote_ref=quote_ref, profile=profile, workspace_ref=workspace_ref
    ).first()
    if quote is None:
        raise RuleBroken("This quote was not found.")
    if quote.paid_at:
        raise RuleBroken("This quote is already paid.")
    if quote.expires_at <= timezone.now():
        raise RuleBroken("This quote has expired.")
    purchase, checkout = start_purchase(
        profile,
        Purchase.Kind.PLUGIN_BUILD,
        quote.amount,
        quote.pk,
        workspace_ref=workspace_ref,
        external_ref=quote_ref,
    )
    return {"purchase_id": purchase.pk, "checkout": checkout}


def record_quote(profile: Profile, data: dict) -> WorkezQuote:
    if data["tier"] not in settings.WORKEZ_PLUGIN_TIERS:
        raise RuleBroken("Unknown plugin tier.")
    with transaction.atomic():
        quote, created = WorkezQuote.objects.get_or_create(
            quote_ref=data["quote_ref"], defaults={**data, "profile": profile}
        )
        same_owner = quote.profile_id == profile.pk and quote.workspace_ref == data["workspace_ref"]
        if not same_owner:
            raise RuleBroken("This quote belongs to another workspace.")
        if created:
            append_audit(
                "billing",
                profile.account,
                "workez.quote_recorded",
                quote,
                {"tier": quote.tier, "amount": str(quote.amount)},
            )
    return quote
