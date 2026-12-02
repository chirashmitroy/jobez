from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.billing.models import BillingProfile, Plan, Subscription

PLAN_PRICES = {
    "STANDARD": Decimal("499.00"),
    "INSURED": Decimal("899.00"),
    "INSURED_PLUS": Decimal("1499.00"),
}
QUOTAS = {1: 1, 6: 3, 12: 6}


def plan_for(tier="STANDARD", months=1):
    quota = QUOTAS[months] if tier == "INSURED_PLUS" else 0
    plan, _ = Plan.objects.get_or_create(
        tier=tier,
        duration_months=months,
        defaults={
            "display_name": tier.replace("_", " ").title(),
            "price": PLAN_PRICES[tier] * months,
            "verification_quota": quota,
            "assessment_quota": quota,
        },
    )
    return plan


def give_active_plan(profile, tier="STANDARD", months=1, days_left=20):
    now = timezone.now()
    return Subscription.objects.create(
        profile=profile,
        plan=plan_for(tier, months),
        status=Subscription.Status.ACTIVE,
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=days_left),
        provider_ref=f"seed_{profile.pk}_{tier}_{months}",
    )


def give_billing_profile(profile, state_code="24", gstin=""):
    billing, _ = BillingProfile.objects.get_or_create(
        profile=profile,
        defaults={
            "legal_name": profile.full_name or "Demo Buyer",
            "address_line": "12 CG Road",
            "city": "Ahmedabad",
            "state_code": state_code,
            "pincode": "380009",
            "gstin": gstin,
        },
    )
    return billing
