import hashlib
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.billing.gateways import FAILED, PAID, WebhookResult
from apps.billing.models import INSURED_TIERS, LedgerEntry, Payment, Purchase, Subscription, WebhookEvent
from apps.billing.services import coupons, refunds
from apps.billing.services.documents import issue_invoice
from apps.billing.services.ledger import record_ledger_entry
from apps.billing.services.subscriptions import (
    announce_changes,
    apply_purchase_result,
    apply_subscription_result,
    gateway,
)
from apps.core.audit import append_audit
from apps.core.signals import chargeback_received
from apps.notifications.services import notify

RECONCILE_AFTER = timedelta(minutes=15)
METHODS = {"upi": "UPI", "card": "CARD", "netbanking": "NETBANKING", "wallet": "WALLET"}


def record_webhook_event(provider: str, event_id: str, raw_body: bytes) -> bool:
    try:
        with transaction.atomic():
            WebhookEvent.objects.create(
                provider=provider, event_id=event_id, payload_hash=hashlib.sha256(raw_body).hexdigest()
            )
    except IntegrityError:
        return False
    return True


def is_insured(payment: Payment) -> bool:
    return payment.subscription_id is not None and payment.subscription.plan.tier in INSURED_TIERS


def book_capture(payment: Payment) -> None:
    record_ledger_entry(LedgerEntry.Kind.PAYMENT, payment.amount, payment.profile, "payment", payment.pk)
    if is_insured(payment):
        reserve = (payment.amount * Decimal(settings.GUARANTEE_RESERVE_PERCENT) / 100).quantize(
            Decimal("0.01")
        )
        record_ledger_entry(
            LedgerEntry.Kind.RESERVE, reserve, payment.profile, "payment", payment.pk, "Guarantee reserve"
        )
    issue_invoice(payment)
    if payment.coupon_id and payment.subscription_id:
        coupons.redeem(payment.coupon, payment.profile, payment.subscription, payment.discount)


def capture(payment: Payment, result: WebhookResult) -> None:
    payment.status = Payment.Status.CAPTURED
    payment.gateway_payment_id = result.payment_id or f"pay_{payment.gateway_order_id}"
    payment.method = METHODS.get(str(result.entity.get("method", "")).lower(), "")
    payment.payment_fingerprint = result.payment_fingerprint
    payment.captured_at = timezone.now()
    payment.save()
    append_audit("billing", None, "payment.captured", payment, {"payment_id": payment.gateway_payment_id})
    book_capture(payment)


def refund_duplicate(original: Payment, result: WebhookResult) -> None:
    duplicate = Payment.objects.create(
        profile=original.profile,
        subscription=original.subscription,
        purchase=original.purchase,
        gateway_order_id=original.gateway_order_id,
        amount=original.amount,
    )
    capture(duplicate, result)
    refunds.start_system_refund(duplicate, duplicate.amount, "Duplicate payment for the same order")
    notify(
        original.profile,
        "billing.duplicate_refund",
        {"amount": duplicate.amount},
        {"payment_id": duplicate.pk},
    )


def apply_order_result(payment: Payment, result: WebhookResult) -> None:
    if payment.subscription_id:
        subscription = (
            Subscription.objects.select_for_update()
            .select_related("plan", "profile")
            .get(pk=payment.subscription_id)
        )
        apply_subscription_result(subscription, result)
    else:
        purchase = Purchase.objects.select_for_update().select_related("profile").get(pk=payment.purchase_id)
        apply_purchase_result(purchase, result)


def handle_status(result: WebhookResult) -> None:
    payments = Payment.objects.select_for_update(of=("self",)).select_related(
        "profile", "subscription__plan", "purchase"
    )
    payment = payments.filter(gateway_order_id=result.reference).order_by("id").first()
    if payment is None:
        return
    if payment.status == Payment.Status.CAPTURED:
        if result.status == PAID and result.payment_id and result.payment_id != payment.gateway_payment_id:
            if not Payment.objects.filter(gateway_payment_id=result.payment_id).exists():
                refund_duplicate(payment, result)
        return
    if payment.status != Payment.Status.CREATED:
        return
    if result.status == PAID:
        capture(payment, result)
    else:
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status", "updated_at"])
    apply_order_result(payment, result)


def handle_chargeback(result: WebhookResult, won: bool) -> None:
    payment = (
        Payment.objects.select_for_update(of=("self",))
        .select_related("profile", "subscription")
        .filter(gateway_payment_id=result.payment_id)
        .first()
    )
    if payment is None:
        return
    if not won and payment.status != Payment.Status.CHARGEBACK:
        payment.status = Payment.Status.CHARGEBACK
        payment.save(update_fields=["status", "updated_at"])
        record_ledger_entry(
            LedgerEntry.Kind.CHARGEBACK, -payment.amount, payment.profile, "payment", payment.pk
        )
        cancelled = Subscription.objects.filter(pk=payment.subscription_id).update(
            status=Subscription.Status.CANCELLED, cancel_reason="CHARGEBACK"
        )
        announce_changes([payment.subscription_id] if cancelled else [], "cancelled")
        notify(payment.profile, "billing.chargeback", {"amount": payment.amount}, {"payment_id": payment.pk})
        profile = payment.profile
        transaction.on_commit(
            lambda: chargeback_received.send(sender=Payment, profile=profile, payment=payment)
        )
    elif won and payment.status == Payment.Status.CHARGEBACK:
        payment.status = Payment.Status.CAPTURED
        payment.save(update_fields=["status", "updated_at"])
        record_ledger_entry(
            LedgerEntry.Kind.CHARGEBACK_REVERSAL, payment.amount, payment.profile, "payment", payment.pk
        )
        restored = Subscription.objects.filter(pk=payment.subscription_id, ends_at__gt=timezone.now()).update(
            status=Subscription.Status.ACTIVE, cancel_reason=""
        )
        announce_changes([payment.subscription_id] if restored else [], "activated")


def dispatch(result: WebhookResult) -> None:
    if result.status in (PAID, FAILED):
        handle_status(result)
    elif result.event == "refund.processed":
        refunds.mark_processed(result.entity.get("id", ""))
    elif result.event in ("payment.dispute.lost", "payment.dispute.created"):
        handle_chargeback(result, won=False)
    elif result.event == "payment.dispute.won":
        handle_chargeback(result, won=True)


def handle_payment_webhook(request) -> None:
    payment_gateway = gateway()
    result = payment_gateway.parse_webhook(request)
    with transaction.atomic():
        if record_webhook_event(payment_gateway.name, result.event_id, request.body):
            dispatch(result)


def reconcile_pending_payments() -> int:
    payment_gateway = gateway()
    stale = Payment.objects.filter(
        status=Payment.Status.CREATED, created_at__lte=timezone.now() - RECONCILE_AFTER
    )
    applied = 0
    for order_id in stale.values_list("gateway_order_id", flat=True)[:500]:
        status = payment_gateway.payment_status(order_id)
        if status.get("status") not in ("captured", "failed"):
            continue
        result = WebhookResult(
            event_id=f"reconcile:{status.get('id', order_id)}",
            reference=order_id,
            status=PAID if status["status"] == "captured" else FAILED,
            payment_fingerprint=str(status.get("fingerprint", "")),
            payment_id=str(status.get("id", "")),
            entity=status,
        )
        with transaction.atomic():
            if record_webhook_event(payment_gateway.name, result.event_id, b""):
                handle_status(result)
                applied += 1
    return applied
