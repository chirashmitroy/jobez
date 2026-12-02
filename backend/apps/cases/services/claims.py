from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from apps.billing.selectors import has_active_plan, in_grace, insured_coverage_on, insured_subscriptions_on
from apps.cases.models import Case, CaseEvidence, CaseLink, ClaimAssessment
from apps.cases.services.evidence import add_evidence
from apps.cases.services.linked import are_linked
from apps.cases.services.opening import (
    FRAUD_CATEGORIES,
    add_linked_profiles,
    after_open,
    create_case,
    link_cases,
)
from apps.core.exceptions import RuleBroken
from apps.interactions.models import Application
from apps.market.models import Project
from apps.trust.models import Flag
from apps.trust.selectors import active_strikes
from apps.trust.services.ramp import open_flag
from apps.users.models import Profile


def insured_tier_on(profile: Profile, day) -> str | None:
    subscription = (
        insured_subscriptions_on(profile, day).select_related("plan").order_by("-plan__price").first()
    )
    return subscription.plan.tier if subscription else None


def engagement_between(claimant: Profile, respondent: Profile, data: dict):
    application = data.get("application")
    if application is not None and {application.applicant_id, application.project.owner_id} == {
        claimant.pk,
        respondent.pk,
    }:
        return application
    project = data.get("project")
    if project is not None and project.owner_id == respondent.pk:
        return project
    return (
        Application.objects.filter(
            Q(applicant=claimant, project__owner=respondent)
            | Q(applicant=respondent, project__owner=claimant)
        )
        .select_related("project")
        .first()
    )


def recorded_amount(engagement) -> Decimal | None:
    if isinstance(engagement, Application):
        if engagement.status == Application.Status.ACCEPTED and engagement.quoted_amount:
            return engagement.quoted_amount
        return engagement.project.payment_amount
    if isinstance(engagement, Project):
        return engagement.payment_amount
    return None


def approved_this_year(claimant: Profile) -> Decimal:
    since = timezone.now() - timedelta(days=365)
    total = ClaimAssessment.objects.filter(
        case__complainant=claimant, case__outcome=Case.Outcome.CLAIM_APPROVED, case__decided_at__gte=since
    ).aggregate(total=Sum("approved_amount"))["total"]
    return total or Decimal("0")


def check_coverage(claimant: Profile, day) -> str:
    tier = insured_tier_on(claimant, day)
    if tier is None or not (has_active_plan(claimant) or in_grace(claimant)):
        raise RuleBroken("You need an active protected plan on the incident date and today.")
    if not insured_coverage_on(claimant, day):
        raise RuleBroken("Your identity (KYC) was not verified on the incident date.")
    return tier


def check_claim_basics(claimant: Profile, respondent, data: dict) -> object:
    if respondent is None or respondent.pk == claimant.pk:
        raise RuleBroken("Name the person you paid.")
    engagement = engagement_between(claimant, respondent, data)
    if engagement is None:
        raise RuleBroken("The loss must relate to a project or application on this platform.")
    if data["incident_date"] < timezone.localdate() - timedelta(days=settings.CLAIM_WINDOW_DAYS):
        raise RuleBroken(f"Claims must be filed within {settings.CLAIM_WINDOW_DAYS} days of the incident.")
    if not data.get("transaction_ref") or not data.get("payment_proof"):
        raise RuleBroken("Add payment proof with the UPI or bank reference.")
    recorded = recorded_amount(engagement)
    if recorded is None or data["amount_involved"] > recorded:
        raise RuleBroken("The amount paid is more than the amount recorded in the project terms.")
    return engagement


def check_claim_conduct(claimant: Profile, respondent: Profile, data: dict) -> None:
    fraud = data["category"] in FRAUD_CATEGORIES
    if (
        fraud
        and data["amount_involved"] >= settings.CYBERCELL_REQUIRED_AMOUNT
        and not data.get("cybercell_ack_number")
    ):
        raise RuleBroken(
            "File a cyber crime complaint (cybercrime.gov.in or 1930) and enter the acknowledgement number."
        )
    if active_strikes(claimant).exists():
        raise RuleBroken("Claims are not available while your account has an active strike.")


def check_caps(claimant: Profile, tier: str, amount: Decimal) -> None:
    per_claim = Decimal(str(settings.CLAIM_CAP_PER_CLAIM.get(tier, 0)))
    remaining = Decimal(str(settings.CLAIM_CAP_PER_YEAR.get(tier, 0))) - approved_this_year(claimant)
    if per_claim <= 0 or remaining <= 0:
        raise RuleBroken("Your yearly protection limit has been used.")


def refuse_linked(claimant: Profile, respondent: Profile, data: dict, staff=None) -> None:
    open_flag(
        claimant,
        Flag.Kind.SHARED_DEVICE,
        {"respondent_id": respondent.pk, "reason": "Claim between linked accounts"},
        f"claim-link:{claimant.pk}:{respondent.pk}",
    )
    case = create_case(
        claimant,
        respondent,
        Case.Kind.SCAM,
        {**data, "summary": f"Linked-account claim: {data['summary']}"},
        staff,
    )
    add_linked_profiles(case, [claimant, respondent], staff)
    after_open(case)


LINKED_REFUSAL = "This claim cannot be accepted. Our team will review it."


def check_claim_eligibility(claimant: Profile, respondent, data: dict) -> str:
    tier = check_coverage(claimant, data["incident_date"])
    check_claim_basics(claimant, respondent, data)
    check_claim_conduct(claimant, respondent, data)
    if are_linked(claimant, respondent):
        with transaction.atomic():
            refuse_linked(claimant, respondent, data)
        raise RuleBroken(LINKED_REFUSAL)
    check_caps(claimant, tier, data["amount_involved"])
    return tier


def open_claim(claimant: Profile, data: dict, source_case: Case | None = None) -> Case:
    respondent = data.get("respondent")
    check_claim_eligibility(claimant, respondent, data)
    with transaction.atomic():
        case = create_case(claimant, respondent, Case.Kind.CLAIM, data)
        proof = {
            "kind": CaseEvidence.Kind.PAYMENT_PROOF,
            "file": data["payment_proof"],
            "transaction_ref": data["transaction_ref"],
        }
        add_evidence(case, claimant.account, proof)
        if source_case is not None:
            link_cases(source_case, case, CaseLink.Relation.SPAWNED)
        after_open(case)
    return case


def claim_from_dispute(dispute: Case, claimant: Profile, data: dict) -> Case:
    if dispute.kind not in (Case.Kind.DISPUTE, Case.Kind.SCAM) or dispute.complainant_id != claimant.pk:
        raise RuleBroken("A claim can only be started from your own dispute or scam report.")
    if Case.objects.filter(kind=Case.Kind.CLAIM, links_in__from_case=dispute).exists():
        raise RuleBroken("A claim was already started from this case.")
    copied = {
        "respondent": dispute.respondent,
        "application": dispute.application,
        "project": dispute.project,
        "category": dispute.category,
        "incident_date": dispute.incident_date,
        "summary": dispute.summary,
    }
    return open_claim(claimant, {**copied, **data}, source_case=dispute)
