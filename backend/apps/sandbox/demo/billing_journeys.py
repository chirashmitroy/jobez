from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.billing.gateways import PAID, WebhookResult
from apps.billing.models import Coupon, CreditNote, Payment, Refund
from apps.billing.services.payments import dispatch, record_webhook_event
from apps.billing.services.refunds import approve_refund, request_cooling_off_refund
from apps.billing.services.subscriptions import start_subscription
from apps.billing.tests.factories import give_billing_profile, plan_for
from apps.sandbox.demo.people import make_person


def capture(order_id: str, event_id: str, payment_id: str) -> None:
    result = WebhookResult(
        event_id=event_id, reference=order_id, status=PAID, payment_id=payment_id, entity={"method": "upi"}
    )
    with transaction.atomic():
        if record_webhook_event("demo", event_id, event_id.encode()):
            dispatch(result)


def buy(profile, tier, months, label, coupon_code=""):
    subscription, checkout = start_subscription(profile, plan_for(tier, months), coupon_code)
    capture(checkout["order_id"], f"demo_{label}_{subscription.pk}", f"pay_demo_{label}_{subscription.pk}")
    subscription.refresh_from_db()
    return subscription, checkout


def buyer(key, first, last, state_code="24", kyc=False):
    profile = make_person(key, first, last, days_old=120, kyc=kyc, plan=False)
    give_billing_profile(profile, state_code=state_code)
    return profile


def demo_coupon() -> Coupon:
    now = timezone.now()
    coupon, _ = Coupon.objects.get_or_create(
        code="DEMO20",
        defaults={
            "kind": Coupon.Kind.PERCENT,
            "value": 20,
            "valid_from": now - timedelta(days=1),
            "valid_until": now + timedelta(days=60),
            "max_redemptions": 100,
        },
    )
    return coupon


def billing_journeys(staff_set) -> dict:
    staff = staff_set["accounts"]
    meera = buyer("meera", "Meera", "Joshi", kyc=True)
    buy(meera, "STANDARD", 6, "meera_standard")
    upgraded, _ = buy(meera, "INSURED_PLUS", 6, "meera_upgrade")
    tara = buyer("tara", "Tara", "Nair", state_code="27")
    buy(tara, "STANDARD", 1, "tara")
    refund = request_cooling_off_refund(tara, Payment.objects.get(profile=tara))
    approve_refund(refund, staff["FINANCE"])
    dev = buyer("dev", "Dev", "Malhotra")
    _, checkout = buy(dev, "STANDARD", 1, "dev_first")
    capture(checkout["order_id"], f"demo_dev_second_{dev.pk}", f"pay_demo_dev_second_{dev.pk}")
    isha = buyer("isha", "Isha", "Bhatt")
    demo_coupon()
    with_coupon, _ = buy(isha, "STANDARD", 12, "isha_coupon", "DEMO20")
    return {
        "upgrade_credit_note": CreditNote.objects.filter(invoice__profile=meera).first(),
        "cooling_off_refund": refund,
        "duplicate_refunds": Refund.objects.filter(payment__profile=dev).count(),
        "coupon_subscription": with_coupon,
        "people": {"meera": meera, "tara": tara, "dev": dev, "isha": isha},
    }
