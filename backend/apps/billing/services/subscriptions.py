import calendar
from datetime import datetime
from decimal import ROUND_DOWN, Decimal

from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.billing.gateways import PAID, WebhookResult
from apps.billing.models import (
    INSURED_TIERS,
    BillingProfile,
    Invoice,
    Payment,
    Plan,
    Product,
    Purchase,
    Subscription,
)
from apps.billing.selectors import active_subscription, latest_paid_end, plan_cache_key
from apps.billing.services import coupons
from apps.billing.services.documents import issue_credit_note
from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.core.providers import get_provider
from apps.core.signals import purchase_paid, subscription_changed
from apps.notifications.services import notify
from apps.users.models import Profile

KYC_REQUIRED = "Verify your identity (KYC) before buying a protected plan."
TIER_RANK = {
    "STANDARD": 0,
    "INSURED": 1,
    "INSURED_PLUS": 2,
    "WORKEZ_SOLO": 0,
    "WORKEZ_TEAM": 1,
    "WORKEZ_BUSINESS": 2,
}
MINIMUM_CHARGE = Decimal("1.00")


def add_months(moment: datetime, months: int) -> datetime:
    month_index = moment.month - 1 + months
    year = moment.year + month_index // 12
    month = month_index % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def gateway():
    return get_provider("PAYMENT_GATEWAY_CLASS")


def forget_plan_status(profile_id: int) -> None:
    cache.delete(plan_cache_key(profile_id))


def unused_value(subscription: Subscription) -> Decimal:
    now = timezone.now()
    total_days = (subscription.ends_at - subscription.starts_at).days or 1
    remaining_days = max(0, (subscription.ends_at - now).days)
    value = subscription.plan.price * remaining_days / total_days
    return value.quantize(Decimal("1"), rounding=ROUND_DOWN)


def upgrade_from(profile: Profile, plan: Plan, workspace_ref: str = "") -> Subscription | None:
    current = active_subscription(profile, plan.product, workspace_ref)
    if current is None or TIER_RANK[plan.tier] <= TIER_RANK[current.plan.tier]:
        return None
    return current


def check_can_buy(profile: Profile, plan: Plan, workspace_ref: str = "") -> None:
    if not plan.is_active:
        raise RuleBroken("This plan is not available.")
    if (plan.product == Product.WORKEZ) != bool(workspace_ref):
        raise RuleBroken("Work-Ez plans are bought for one workspace.")
    if plan.tier in INSURED_TIERS and not profile.kyc_verified:
        raise RuleBroken(KYC_REQUIRED)
    if not BillingProfile.objects.filter(profile=profile).exists():
        raise RuleBroken("Add your billing details before checkout.")


def create_payment(
    profile, amount, discount, order_id, coupon=None, subscription=None, purchase=None
) -> Payment:
    return Payment.objects.create(
        profile=profile,
        subscription=subscription,
        purchase=purchase,
        gateway_order_id=order_id,
        amount=amount,
        discount=discount,
        coupon=coupon,
    )


def start_subscription(
    profile: Profile, plan: Plan, coupon_code: str = "", workspace_ref: str = ""
) -> tuple[Subscription, dict]:
    check_can_buy(profile, plan, workspace_ref)
    with transaction.atomic():
        coupon = coupons.locked_coupon(coupon_code) if coupon_code else None
        if coupon_code:
            coupons.check_coupon(coupon, profile, plan)
        replaces = upgrade_from(profile, plan, workspace_ref)
        credit = unused_value(replaces) if replaces else Decimal("0")
        discount = coupons.coupon_discount(coupon, plan.price - credit) if coupon else Decimal("0")
        amount = max(MINIMUM_CHARGE, plan.price - credit - discount)
        subscription = Subscription.objects.create(
            profile=profile, plan=plan, replaces=replaces, upgrade_credit=credit, workspace_ref=workspace_ref
        )
        checkout = gateway().start_checkout(
            "SUBSCRIPTION", f"sub_{subscription.pk}", amount, plan.currency, profile
        )
        subscription.provider_ref = checkout["order_id"]
        subscription.save(update_fields=["provider_ref", "updated_at"])
        create_payment(
            profile, amount, discount + credit, checkout["order_id"], coupon, subscription=subscription
        )
    return subscription, checkout


def start_purchase(profile: Profile, kind: str, amount, target_id=None, **workez) -> tuple[Purchase, dict]:
    if not BillingProfile.objects.filter(profile=profile).exists():
        raise RuleBroken("Add your billing details before checkout.")
    with transaction.atomic():
        purchase = Purchase.objects.create(
            profile=profile, kind=kind, amount=amount, target_id=target_id, **workez
        )
        checkout = gateway().start_checkout(kind, f"pur_{purchase.pk}", amount, purchase.currency, profile)
        purchase.provider_ref = checkout["order_id"]
        purchase.save(update_fields=["provider_ref", "updated_at"])
        create_payment(profile, amount, Decimal("0"), checkout["order_id"], purchase=purchase)
    return purchase, checkout


def finish_upgrade(old: Subscription, new: Subscription) -> None:
    Subscription.objects.filter(pk=old.pk).update(
        status=Subscription.Status.CANCELLED, cancel_reason="UPGRADED"
    )
    invoice = Invoice.objects.filter(
        payment__subscription=old, payment__status=Payment.Status.CAPTURED
    ).first()
    if invoice is not None and new.upgrade_credit > 0:
        issue_credit_note(invoice, min(new.upgrade_credit, invoice.total), "CANCELLATION")


def activate_subscription(subscription: Subscription, fingerprint: str) -> None:
    now = timezone.now()
    current_end = None
    if not subscription.replaces_id:
        current_end = latest_paid_end(
            subscription.profile, subscription.plan.product, subscription.workspace_ref
        )
    subscription.starts_at = max(now, current_end) if current_end else now
    subscription.ends_at = add_months(subscription.starts_at, subscription.plan.duration_months)
    subscription.status = Subscription.Status.ACTIVE
    subscription.payment_fingerprint = fingerprint
    subscription.save()
    if subscription.replaces_id:
        finish_upgrade(subscription.replaces, subscription)
    profile = subscription.profile
    ends = f"{timezone.localtime(subscription.ends_at):%d %b %Y}"
    transaction.on_commit(lambda: forget_plan_status(profile.pk))
    announce_change(subscription, "activated")
    notify(
        profile,
        "billing.subscription_active",
        {"plan": subscription.plan.display_name, "ends_at": ends},
        {"subscription_id": subscription.pk},
    )


def announce_change(subscription: Subscription, change: str) -> None:
    announce_changes([subscription.pk], change)


def announce_changes(subscription_ids: list, change: str) -> None:
    for subscription_id in subscription_ids:
        transaction.on_commit(
            lambda pk=subscription_id: subscription_changed.send(
                sender=Subscription, subscription_id=pk, change=change
            )
        )


def apply_subscription_result(subscription: Subscription, result: WebhookResult) -> None:
    if subscription.status != Subscription.Status.PENDING:
        return
    if result.status == PAID:
        activate_subscription(subscription, result.payment_fingerprint)
    else:
        subscription.status = Subscription.Status.FAILED
        subscription.save(update_fields=["status", "updated_at"])
        notify(subscription.profile, "billing.payment_failed", {"item": subscription.plan.display_name})
    append_audit(
        "billing",
        None,
        f"subscription.{subscription.status.lower()}",
        subscription,
        {"event": result.event_id},
    )


WORKEZ_EXTRA_FIELDS = {Purchase.Kind.WORKEZ_SEATS: "extra_seats", Purchase.Kind.WORKEZ_SPACES: "extra_spaces"}


def add_workez_extras(purchase: Purchase) -> None:
    field = WORKEZ_EXTRA_FIELDS.get(purchase.kind)
    if field is None:
        return
    Subscription.objects.filter(pk=purchase.target_id).update(**{field: F(field) + purchase.quantity})
    announce_changes([purchase.target_id], "extras_changed")


def apply_purchase_result(purchase: Purchase, result: WebhookResult) -> None:
    if purchase.status != Purchase.Status.PENDING:
        return
    purchase.payment_fingerprint = result.payment_fingerprint
    if result.status == PAID:
        purchase.status = Purchase.Status.PAID
        add_workez_extras(purchase)
        notify(purchase.profile, "billing.purchase_paid", {"item": purchase.get_kind_display().lower()})
        transaction.on_commit(lambda: purchase_paid.send(sender=Purchase, purchase=purchase))
    else:
        purchase.status = Purchase.Status.FAILED
        notify(purchase.profile, "billing.payment_failed", {"item": purchase.get_kind_display().lower()})
    purchase.save(update_fields=["status", "payment_fingerprint", "updated_at"])
    append_audit("billing", None, f"purchase.{purchase.status.lower()}", purchase, {"event": result.event_id})
