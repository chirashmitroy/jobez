from decimal import ROUND_DOWN, Decimal

from django.db.models import F
from django.utils import timezone

from apps.billing.models import Coupon, CouponRedemption, Plan
from apps.core.exceptions import RuleBroken
from apps.users.models import Profile

INVALID_COUPON = "This coupon cannot be used."


def coupon_discount(coupon: Coupon, price: Decimal) -> Decimal:
    if coupon.kind == Coupon.Kind.PERCENT:
        discount = (price * coupon.value / 100).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    else:
        discount = coupon.value
    if coupon.max_discount is not None:
        discount = min(discount, coupon.max_discount)
    return min(discount, price)


def check_coupon(coupon: Coupon | None, profile: Profile, plan: Plan) -> None:
    now = timezone.now()
    if coupon is None or not coupon.is_active or not (coupon.valid_from <= now <= coupon.valid_until):
        raise RuleBroken(INVALID_COUPON)
    if coupon.applies_to_tiers and plan.tier not in coupon.applies_to_tiers:
        raise RuleBroken("This coupon does not apply to this plan.")
    if coupon.max_redemptions and coupon.redeemed_count >= coupon.max_redemptions:
        raise RuleBroken("This coupon has been fully used.")
    used = CouponRedemption.objects.filter(coupon=coupon, profile=profile).count()
    if used >= coupon.per_profile_limit:
        raise RuleBroken("You already used this coupon.")


def locked_coupon(code: str) -> Coupon | None:
    return Coupon.objects.select_for_update().filter(code=code.strip().upper()).first()


def preview_discount(code: str, profile: Profile, plan: Plan) -> Decimal:
    coupon = Coupon.objects.filter(code=code.strip().upper()).first()
    check_coupon(coupon, profile, plan)
    return coupon_discount(coupon, plan.price)


def redeem(coupon: Coupon, profile: Profile, subscription, discount: Decimal) -> None:
    created = CouponRedemption.objects.get_or_create(
        coupon=coupon, profile=profile, subscription=subscription, defaults={"discount_amount": discount}
    )[1]
    if created:
        Coupon.objects.filter(pk=coupon.pk).update(redeemed_count=F("redeemed_count") + 1)
