from datetime import datetime, time, timedelta
from decimal import ROUND_DOWN, Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.billing.models import LedgerEntry
from apps.billing.services.ledger import reserve_balance
from apps.cases.models import Case, ClaimAssessment, Payout, Visibility
from apps.cases.payout import ClaimEvidence, recommended_payout_percent
from apps.cases.services.claims import approved_this_year, insured_tier_on
from apps.cases.services.events import record_event
from apps.cases.services.flow import move, notify_decision, penalise
from apps.cases.services.opening import spawn_case
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.ranking.models import PenaltyEvent
from apps.trust.services.strikes import issue_strike

EVIDENCE_FLAGS = (
    "payment_verified",
    "all_communication_on_platform",
    "respondent_fraud_confirmed",
    "claimant_established",
    "reported_within_72_hours",
    "cybercell_complaint_filed",
    "terms_recorded",
)
CLAIMS_APPROVER = "CLAIMS_APPROVER"
ESTABLISHED_DAYS = 90


def linked_scam_confirmed(case: Case) -> bool:
    linked = Case.objects.filter(links_out__to_case=case) | Case.objects.filter(links_in__from_case=case)
    return linked.filter(kind=Case.Kind.SCAM, outcome=Case.Outcome.FRAUD_CONFIRMED).exists()


def snapshot_flags(case: Case) -> dict:
    snapshot = case.snapshots.order_by("-taken_at").first()
    data = snapshot.data if snapshot else {}
    engagement = data.get("engagement") or {}
    respondent_contact = [
        item
        for item in data.get("trust", {}).get("risk_assessments", [])
        if item["author_id"] == case.respondent_id and "Shares contact details" in item["reasons"]
    ]
    return {
        "all_communication_on_platform": bool(data.get("chat")) and not respondent_contact,
        "terms_recorded": bool((engagement.get("project") or {}).get("payment_amount"))
        and bool((engagement.get("application") or {}).get("quoted_amount")),
    }


def automatic_flags(case: Case) -> dict:
    claimant = case.complainant
    incident_start = timezone.make_aware(datetime.combine(case.incident_date, time.min))
    age_days = (incident_start - claimant.account.date_joined).days
    return {
        "respondent_fraud_confirmed": linked_scam_confirmed(case),
        "claimant_established": claimant.phone_verified
        and claimant.kyc_verified
        and age_days >= ESTABLISHED_DAYS,
        "reported_within_72_hours": case.created_at - incident_start <= timedelta(hours=72),
        "cybercell_complaint_filed": bool(case.cybercell_ack_number),
        **snapshot_flags(case),
    }


def recovered_for(case: Case) -> Decimal:
    total = LedgerEntry.objects.filter(
        kind=LedgerEntry.Kind.RECOVERY, reference_type="case", reference_id=str(case.pk)
    )
    return total.aggregate(total=Sum("amount"))["total"] or Decimal("0")


def eligible_amount(case: Case) -> Decimal:
    tier = insured_tier_on(case.complainant, case.incident_date)
    per_claim = Decimal(str(settings.CLAIM_CAP_PER_CLAIM.get(tier, 0)))
    yearly_left = Decimal(str(settings.CLAIM_CAP_PER_YEAR.get(tier, 0))) - approved_this_year(
        case.complainant
    )
    recovered = recovered_for(case)
    return max(Decimal("0"), min(case.amount_involved, per_claim, yearly_left) - recovered)


def check_percent(recommended: int, approved: int, override_reason: str) -> None:
    if not settings.CLAIM_MIN_PERCENT <= approved <= settings.CLAIM_MAX_PERCENT:
        raise RuleBroken(
            f"Approved percent must be between {settings.CLAIM_MIN_PERCENT} and {settings.CLAIM_MAX_PERCENT}."
        )
    if approved != recommended and not override_reason.strip():
        raise RuleBroken("Explain why the approved percent differs from the recommendation.")


def assess_claim(
    case: Case, staff, ticks: dict, proposed: str, reason: str, approved_percent=None, override_reason=""
):
    if case.kind != Case.Kind.CLAIM or case.status in (Case.Status.DECIDED, Case.Status.CLOSED):
        raise RuleBroken("This claim cannot be assessed.")
    flags = {**automatic_flags(case), "payment_verified": bool(ticks.get("payment_verified"))}
    recommended = recommended_payout_percent(ClaimEvidence(**{name: flags[name] for name in EVIDENCE_FLAGS}))
    approved = 0 if proposed == Case.Outcome.CLAIM_REJECTED else (approved_percent or recommended)
    if proposed == Case.Outcome.CLAIM_APPROVED:
        check_percent(recommended, approved, override_reason)
    amount = eligible_amount(case)
    with transaction.atomic():
        assessment, _ = ClaimAssessment.objects.update_or_create(
            case=case,
            defaults={
                **flags,
                "eligible_amount": amount,
                "recommended_percent": recommended,
                "approved_percent": approved,
                "override_reason": override_reason,
                "approved_amount": (amount * approved / 100).quantize(Decimal("1"), rounding=ROUND_DOWN),
                "proposed_outcome": proposed,
                "proposed_reason": reason,
                "assessed_by": staff,
                "approved_by": None,
                "second_approved_by": None,
            },
        )
        move(case, Case.Status.DECISION_PENDING, staff, {"proposed": proposed})
        record_event(
            case,
            "CLAIM_ASSESSED",
            staff,
            {
                "recommended": recommended,
                "approved_percent": approved,
                "amount": str(assessment.approved_amount),
            },
        )
    return assessment


def check_approver(assessment: ClaimAssessment, approver) -> None:
    if not approver.groups.filter(name=CLAIMS_APPROVER).exists():
        raise NotAllowed("Only claims approvers can approve claims.")
    if approver.pk in (assessment.assessed_by_id, assessment.approved_by_id):
        raise NotAllowed("A different approver is required.")


def needs_second_approval(assessment: ClaimAssessment) -> bool:
    return assessment.approved_amount > settings.CLAIM_SECOND_APPROVAL_AMOUNT


def approve_claim(case: Case, approver) -> ClaimAssessment:
    with transaction.atomic():
        assessment = ClaimAssessment.objects.select_for_update().get(case=case)
        if case.status != Case.Status.DECISION_PENDING or not assessment.proposed_outcome:
            raise RuleBroken("There is no claim decision waiting for approval.")
        check_approver(assessment, approver)
        if assessment.approved_by_id is None:
            assessment.approved_by = approver
        else:
            assessment.second_approved_by = approver
        assessment.save(update_fields=["approved_by", "second_approved_by", "updated_at"])
        record_event(
            case, "CLAIM_APPROVAL", approver, {"second": assessment.second_approved_by_id is not None}
        )
        if needs_second_approval(assessment) and assessment.second_approved_by_id is None:
            return assessment
        finalise_claim(case, assessment)
    return assessment


def finalise_claim(case: Case, assessment: ClaimAssessment) -> None:
    approved = assessment.proposed_outcome == Case.Outcome.CLAIM_APPROVED
    if approved and reserve_balance() < assessment.approved_amount:
        raise RuleBroken("The guarantee reserve cannot cover this claim yet. Ask finance to top it up.")
    case.outcome = assessment.proposed_outcome
    case.outcome_reason = assessment.proposed_reason
    case.decided_by = assessment.approved_by
    case.decided_at = timezone.now()
    case.save()
    move(case, Case.Status.DECIDED, assessment.approved_by, {"outcome": case.outcome})
    if approved:
        Payout.objects.create(
            profile=case.complainant,
            case=case,
            amount=assessment.approved_amount,
            status=Payout.Status.APPROVED,
            approved_by=assessment.approved_by,
            second_approved_by=assessment.second_approved_by,
        )
        record_event(
            case, "PAYOUT_APPROVED", assessment.approved_by, {"amount": str(assessment.approved_amount)}
        )
    notify_decision(case)


def reject_as_fraudulent(case: Case, staff, reason: str) -> Case:
    if case.kind != Case.Kind.CLAIM:
        raise RuleBroken("Only claims can be rejected as fraudulent.")
    with transaction.atomic():
        case.outcome = Case.Outcome.CLAIM_REJECTED
        case.outcome_reason = reason
        case.decided_by = staff
        case.decided_at = timezone.now()
        case.save()
        move(case, Case.Status.DECIDED, staff, {"outcome": case.outcome, "fraudulent": True})
        penalise(case.complainant, case, PenaltyEvent.Kind.FRAUD_CLAIM)
        issue_strike(case.complainant, f"Fraudulent claim {case.number}", None, staff, confirmed_scam=True)
        spawn_case(
            case,
            Case.Kind.SCAM,
            staff,
            respondent=case.complainant,
            summary=f"False claim {case.number}: {reason}",
        )
        record_event(case, "CLAIM_FRAUD_CONFIRMED", staff, {"reason": reason}, Visibility.STAFF_ONLY)
    return case
