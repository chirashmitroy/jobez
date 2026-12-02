import json

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.billing.models import LedgerEntry
from apps.billing.services.ledger import RESERVE_TOPUP, record_ledger_entry
from apps.billing.services.payments import record_webhook_event
from apps.cases.models import Case, Payout, Visibility
from apps.cases.services.events import record_event
from apps.core.exceptions import RuleBroken
from apps.core.providers import get_provider
from apps.core.signing import signature_matches
from apps.notifications.services import notify
from apps.users.services.kyc import names_match


def masked(details: dict) -> str:
    value = details.get("vpa") or details.get("account_number") or ""
    if "@" in value:
        name, _, handle = value.partition("@")
        return f"{name[:2]}***@{handle}"
    return f"****{value[-4:]}"


def set_beneficiary(case: Case, claimant, details: dict) -> Payout:
    payout = Payout.objects.filter(case=case, profile=claimant, status=Payout.Status.APPROVED).first()
    if payout is None or payout.beneficiary:
        raise RuleBroken("There is no approved payout waiting for bank details.")
    check = get_provider("PAYOUT_PROVIDER_CLASS").validate_beneficiary(details)
    if not check.active:
        raise RuleBroken("This UPI id or account could not be verified.")
    expected = claimant.kyc_verified_name or claimant.full_name
    if not names_match(expected, check.registered_name or details.get("name", "")):
        raise RuleBroken("The account holder name must match your verified name.")
    payout.beneficiary = {
        "type": "vpa" if details.get("vpa") else "bank",
        "masked": masked(details),
        "ifsc": details.get("ifsc", ""),
        "name": check.registered_name,
        "account": details.get("vpa") or details.get("account_number"),
    }
    payout.save(update_fields=["beneficiary", "updated_at"])
    record_event(
        case,
        "BENEFICIARY_ADDED",
        claimant.account,
        {"masked": payout.beneficiary["masked"]},
        Visibility.PARTIES,
    )
    send_payout(payout)
    return payout


def send_payout(payout: Payout) -> Payout:
    if settings.PAYOUTS_PAUSED or payout.status != Payout.Status.APPROVED or not payout.beneficiary:
        return payout
    reference = f"case-{payout.case_id}-payout-{payout.pk}"
    gateway_id = get_provider("PAYOUT_PROVIDER_CLASS").create_payout(
        payout.amount, payout.beneficiary, reference
    )
    payout.gateway_payout_id = gateway_id
    payout.status = Payout.Status.PROCESSING
    payout.save(update_fields=["gateway_payout_id", "status", "updated_at"])
    record_event(payout.case, "PAYOUT_SENT", None, {"payout_id": payout.pk, "gateway_id": gateway_id})
    return payout


def mark_paid(payout: Payout) -> None:
    payout.status = Payout.Status.PAID
    payout.paid_at = timezone.now()
    payout.save(update_fields=["status", "paid_at", "updated_at"])
    record_ledger_entry(
        LedgerEntry.Kind.PAYOUT,
        -payout.amount,
        payout.profile,
        "case",
        payout.case_id,
        f"Claim payout {payout.pk}",
    )
    record_event(payout.case, "PAYOUT_PAID", None, {"amount": str(payout.amount)}, Visibility.PARTIES)
    notify(
        payout.profile,
        "case.payout_paid",
        {"number": payout.case.number, "amount": payout.amount},
        {"case_id": payout.case_id},
    )


def mark_failed(payout: Payout) -> None:
    was_paid = payout.status == Payout.Status.PAID
    payout.status = Payout.Status.REVERSED if was_paid else Payout.Status.FAILED
    payout.save(update_fields=["status", "updated_at"])
    if was_paid:
        record_ledger_entry(
            LedgerEntry.Kind.PAYOUT_REVERSAL, payout.amount, payout.profile, "case", payout.case_id
        )
    record_event(payout.case, f"PAYOUT_{payout.status}", None, {"payout_id": payout.pk})
    notify(payout.profile, "case.payout_failed", {"number": payout.case.number}, {"case_id": payout.case_id})


def handle_payout_webhook(request) -> None:
    if not signature_matches(
        request.body, request.headers.get("X-Razorpay-Signature", ""), settings.PAYOUT_WEBHOOK_SECRET
    ):
        raise RuleBroken("Invalid webhook signature.")
    try:
        payload = json.loads(request.body)
        event = payload["event"]
        entity = payload["payload"]["payout"]["entity"]
    except (ValueError, KeyError, TypeError) as error:
        raise RuleBroken("Malformed webhook.") from error
    event_id = request.headers.get("X-Razorpay-Event-Id", "") or f"{event}:{entity.get('id')}"
    with transaction.atomic():
        if not record_webhook_event("payouts", event_id, request.body):
            return
        payout = (
            Payout.objects.select_for_update()
            .select_related("case")
            .filter(gateway_payout_id=entity.get("id"))
            .first()
        )
        if payout is None:
            return
        if event == "payout.processed" and payout.status == Payout.Status.PROCESSING:
            mark_paid(payout)
        elif event in ("payout.failed", "payout.reversed"):
            mark_failed(payout)


def release_paused_payouts() -> int:
    waiting = Payout.objects.filter(status=Payout.Status.APPROVED).exclude(beneficiary={})
    return sum(1 for payout in waiting if send_payout(payout).status == Payout.Status.PROCESSING)


def record_recovery(case: Case, amount, staff, note: str) -> LedgerEntry:
    with transaction.atomic():
        entry = record_ledger_entry(
            LedgerEntry.Kind.RECOVERY, amount, case.respondent, "case", case.pk, note, staff
        )
        record_event(case, "RECOVERY_RECORDED", staff, {"amount": str(amount), "note": note})
    return entry


def top_up_reserve(amount, staff, note: str) -> LedgerEntry:
    return record_ledger_entry(
        LedgerEntry.Kind.ADJUSTMENT, amount, None, RESERVE_TOPUP, "reserve", note, staff
    )
