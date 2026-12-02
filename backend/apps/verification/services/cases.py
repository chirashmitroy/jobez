from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.billing.models import Purchase
from apps.billing.services.refunds import refund_inconclusive_verification
from apps.billing.services.subscriptions import start_purchase
from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.notifications.services import notify
from apps.trust.models import Flag
from apps.trust.services.ramp import open_flag
from apps.users.models import Profile
from apps.verification.models import CaseEvidence, Credential, Funding, VerificationCase
from apps.verification.scan_tasks import scan_verification_evidence
from apps.verification.services.credentials import mark_confirmed
from apps.verification.services.funding import locked_plan_subscription, quota_left

OPEN_STATUSES = (
    VerificationCase.Status.AWAITING_PAYMENT,
    VerificationCase.Status.QUEUED,
    VerificationCase.Status.IN_REVIEW,
)
DECISIONS = (
    VerificationCase.Status.VERIFIED,
    VerificationCase.Status.REJECTED,
    VerificationCase.Status.INCONCLUSIVE,
)


def audit_case(case: VerificationCase, actor, action: str, data: dict | None = None) -> None:
    append_audit(
        "verification", actor, action, case, {"case_id": case.pk, "status": case.status, **(data or {})}
    )


def check_can_verify(profile: Profile, credential: Credential) -> None:
    if credential.level == Credential.Level.CONFIRMED and not credential.revoked_at:
        raise RuleBroken("This credential is already verified.")
    if not credential.document and not credential.reference_contact:
        raise RuleBroken("Add a document or a reference contact first.")
    if credential.cases.filter(status__in=OPEN_STATUSES).exists():
        raise RuleBroken("A verification is already in progress for this credential.")


def request_manual_verification(profile: Profile, credential: Credential):
    check_can_verify(profile, credential)
    with transaction.atomic():
        subscription = locked_plan_subscription(profile)
        used = subscription.verification_cases.filter(funding=Funding.PLAN).count() if subscription else 0
        if quota_left(subscription, used, "verification_quota"):
            case = VerificationCase.objects.create(
                credential=credential,
                method=VerificationCase.Method.MANUAL,
                status=VerificationCase.Status.QUEUED,
                funding=Funding.PLAN,
                subscription=subscription,
            )
            audit_case(case, profile.account, "case.opened", {"funding": Funding.PLAN})
            return case, None
        case = VerificationCase.objects.create(
            credential=credential,
            method=VerificationCase.Method.MANUAL,
            status=VerificationCase.Status.AWAITING_PAYMENT,
            funding=Funding.PURCHASE,
        )
        purchase, checkout = start_purchase(
            profile, Purchase.Kind.VERIFICATION, settings.VERIFICATION_PRICE, case.pk
        )
        case.purchase = purchase
        case.save(update_fields=["purchase", "updated_at"])
        audit_case(case, profile.account, "case.opened", {"funding": Funding.PURCHASE})
    return case, checkout


def queue_paid_case(purchase: Purchase) -> None:
    with transaction.atomic():
        case = (
            VerificationCase.objects.select_for_update()
            .filter(pk=purchase.target_id, purchase=purchase, status=VerificationCase.Status.AWAITING_PAYMENT)
            .first()
        )
        if case is None:
            return
        case.status = VerificationCase.Status.QUEUED
        case.save(update_fields=["status", "updated_at"])
        audit_case(case, None, "case.paid")


def assign_case(case: VerificationCase, staff) -> VerificationCase:
    if case.status not in (VerificationCase.Status.QUEUED, VerificationCase.Status.IN_REVIEW):
        raise RuleBroken("Only queued cases can be assigned.")
    with transaction.atomic():
        case.assigned_to = staff
        case.status = VerificationCase.Status.IN_REVIEW
        case.save(update_fields=["assigned_to", "status", "updated_at"])
        audit_case(case, staff, "case.assigned", {"staff_id": staff.pk})
    return case


def add_case_evidence(case: VerificationCase, staff, note: str, file=None) -> CaseEvidence:
    with transaction.atomic():
        evidence = CaseEvidence.objects.create(case=case, added_by=staff, note=note, file=file or "")
        audit_case(case, staff, "case.evidence_added", {"evidence_id": evidence.pk, "note": note})
        if file:
            transaction.on_commit(lambda: scan_verification_evidence.delay(evidence.pk))
    return evidence


def decide_case(case: VerificationCase, outcome: str, note: str, staff, suspected_forgery: bool = False):
    if outcome not in DECISIONS:
        raise RuleBroken("Unknown decision.")
    if case.status not in (VerificationCase.Status.QUEUED, VerificationCase.Status.IN_REVIEW):
        raise RuleBroken("This case cannot be decided now.")
    with transaction.atomic():
        case.status = outcome
        case.outcome_note = note
        case.decided_at = timezone.now()
        case.suspected_forgery = suspected_forgery and outcome == VerificationCase.Status.REJECTED
        case.assigned_to = case.assigned_to or staff
        case.save()
        audit_case(case, staff, "case.decided", {"note": note, "suspected_forgery": case.suspected_forgery})
        apply_decision(case, staff)
    return case


def apply_decision(case: VerificationCase, staff) -> None:
    credential = case.credential
    if case.status == VerificationCase.Status.VERIFIED:
        mark_confirmed(credential, Credential.Badge.FMC_VERIFIED, staff, case)
        return
    notify(credential.profile, "verification.credential_rejected", {"credential": credential.title})
    if case.status == VerificationCase.Status.INCONCLUSIVE and case.purchase_id:
        refund_inconclusive_verification(case.purchase)
    if case.suspected_forgery:
        open_flag(
            credential.profile,
            Flag.Kind.FORGED_DOCUMENT,
            {"credential_id": credential.pk, "case_id": case.pk},
            f"forgery:{case.pk}",
        )
