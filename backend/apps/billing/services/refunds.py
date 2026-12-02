from datetime import timedelta
from decimal import ROUND_DOWN, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from apps.billing.models import Invoice, LedgerEntry, Payment, Purchase, Refund, Subscription
from apps.billing.services.documents import issue_credit_note
from apps.billing.services.ledger import record_ledger_entry
from apps.billing.services.subscriptions import add_months, announce_changes
from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.core.providers import get_provider
from apps.notifications.services import notify
from apps.users.models import Profile

RUPEE = Decimal("1")


def used_marketplace_since(profile: Profile, since) -> bool:
    activity = (
        Q(projects__created_at__gte=since)
        | Q(applications__created_at__gte=since)
        | Q(messages_sent__created_at__gte=since)
    )
    return Profile.objects.filter(pk=profile.pk).filter(activity).exists()


def in_cooling_off(payment: Payment) -> bool:
    if payment.status != Payment.Status.CAPTURED or payment.captured_at is None:
        return False
    window = payment.captured_at + timedelta(days=settings.REFUND_COOLING_OFF_DAYS)
    return timezone.now() <= window and not used_marketplace_since(payment.profile, payment.captured_at)


def unused_full_months(subscription: Subscription) -> int:
    months = 0
    now = timezone.now()
    while add_months(now, months + 1) <= subscription.ends_at:
        months += 1
    return min(months, subscription.plan.duration_months)


def pro_rata_amount(payment: Payment) -> Decimal:
    subscription = payment.subscription
    if subscription is None or subscription.plan.duration_months == 1:
        return Decimal("0")
    per_month = payment.amount / subscription.plan.duration_months
    gross = per_month * unused_full_months(subscription)
    net = gross * (100 - Decimal(settings.REFUND_FEE_PERCENT)) / 100
    return net.quantize(RUPEE, rounding=ROUND_DOWN)


def refunded_so_far(payment: Payment) -> Decimal:
    active = payment.refunds.exclude(status=Refund.Status.FAILED)
    return active.aggregate(total=Sum("amount"))["total"] or Decimal("0")


def allowed_refund(payment: Payment) -> Decimal:
    if in_cooling_off(payment):
        allowed = payment.amount
    else:
        allowed = pro_rata_amount(payment)
    return max(Decimal("0"), allowed - refunded_so_far(payment))


def create_refund(payment: Payment, amount, reason: str, requested_by=None, credit_reason="REFUND") -> Refund:
    amount = Decimal(amount)
    if amount <= 0 or amount + refunded_so_far(payment) > payment.amount:
        raise RuleBroken("This refund amount is not allowed.")
    refund = Refund.objects.create(
        payment=payment,
        amount=amount,
        reason=reason[:300],
        requested_by=requested_by,
        credit_reason=credit_reason,
    )
    append_audit(
        "billing", requested_by, "refund.requested", refund, {"amount": str(amount), "reason": reason}
    )
    return refund


def request_cooling_off_refund(profile: Profile, payment: Payment) -> Refund:
    if payment.profile_id != profile.pk:
        raise RuleBroken("Payment not found.")
    if not in_cooling_off(payment):
        raise RuleBroken("This payment is outside the cooling-off refund window.")
    return create_refund(
        payment, payment.amount - refunded_so_far(payment), "Cooling-off refund", profile.account
    )


def finance_refund(payment: Payment, amount, reason: str, staff, override: bool = False) -> Refund:
    if not override and Decimal(amount) > allowed_refund(payment):
        raise RuleBroken("This amount is above what the refund rules allow.")
    if override and not reason.strip():
        raise RuleBroken("Give a written reason for the override.")
    return create_refund(payment, amount, reason, staff)


def approve_refund(refund: Refund, staff) -> Refund:
    with transaction.atomic():
        refund = Refund.objects.select_for_update().select_related("payment").get(pk=refund.pk)
        if refund.status != Refund.Status.REQUESTED:
            raise RuleBroken("Only requested refunds can be approved.")
        response = get_provider("PAYMENT_GATEWAY_CLASS").refund(
            refund.payment.gateway_payment_id, refund.amount
        )
        refund.status = Refund.Status.PROCESSING
        refund.gateway_refund_id = str(response["id"])
        refund.approved_by = staff
        refund.save(update_fields=["status", "gateway_refund_id", "approved_by", "updated_at"])
        append_audit(
            "billing", staff, "refund.approved", refund, {"gateway_refund_id": refund.gateway_refund_id}
        )
    return refund


def start_system_refund(payment: Payment, amount, reason: str, credit_reason: str = "REFUND") -> Refund:
    refund = create_refund(payment, amount, reason, None, credit_reason)
    return approve_refund(refund, None)


def settle_order(refund: Refund) -> None:
    payment = refund.payment
    fully = refunded_total(payment) >= payment.amount
    payment.status = Payment.Status.REFUNDED if fully else Payment.Status.PARTIALLY_REFUNDED
    payment.save(update_fields=["status", "updated_at"])
    still_paid = (
        Payment.objects.filter(subscription_id=payment.subscription_id, status=Payment.Status.CAPTURED)
        .exclude(pk=payment.pk)
        .exists()
    )
    if fully and payment.subscription_id and not still_paid:
        cancelled = Subscription.objects.filter(
            pk=payment.subscription_id, status=Subscription.Status.ACTIVE
        ).update(status=Subscription.Status.CANCELLED, cancel_reason="REFUNDED")
        announce_changes([payment.subscription_id] if cancelled else [], "cancelled")
    if fully and payment.purchase_id:
        Purchase.objects.filter(pk=payment.purchase_id).update(status=Purchase.Status.REFUNDED)


def refunded_total(payment: Payment) -> Decimal:
    processed = payment.refunds.filter(status=Refund.Status.PROCESSED)
    return processed.aggregate(total=Sum("amount"))["total"] or Decimal("0")


def mark_processed(gateway_refund_id: str) -> Refund | None:
    refund = (
        Refund.objects.select_for_update(of=("self",))
        .select_related("payment__profile")
        .filter(gateway_refund_id=gateway_refund_id, status=Refund.Status.PROCESSING)
        .first()
    )
    if refund is None:
        return None
    refund.status = Refund.Status.PROCESSED
    refund.processed_at = timezone.now()
    refund.save(update_fields=["status", "processed_at", "updated_at"])
    record_ledger_entry(LedgerEntry.Kind.REFUND, -refund.amount, refund.payment.profile, "refund", refund.pk)
    invoice = Invoice.objects.filter(payment=refund.payment).first()
    if invoice is not None:
        issue_credit_note(invoice, refund.amount, refund.credit_reason, refund)
    settle_order(refund)
    notify(
        refund.payment.profile,
        "billing.refund_processed",
        {"amount": refund.amount},
        {"refund_id": refund.pk},
    )
    return refund


def refund_inconclusive_verification(purchase: Purchase) -> Refund | None:
    payment = purchase.payments.filter(status=Payment.Status.CAPTURED).first()
    if payment is None:
        return None
    share = Decimal(settings.INCONCLUSIVE_REFUND_PERCENT) / 100
    amount = (payment.amount * share).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    return start_system_refund(payment, amount, "Verification was inconclusive")
