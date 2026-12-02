from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.cases.models import Case, Visibility
from apps.cases.services.events import record_event
from apps.cases.services.opening import spawn_case
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.core.signals import case_closed, profile_ranking_inputs_changed
from apps.interactions.models import Application
from apps.notifications.services import notify
from apps.ranking.models import PenaltyEvent
from apps.ranking.services.stats import record_penalty_event
from apps.trust.services.risk import hold_key
from apps.trust.services.strikes import issue_strike
from apps.users.models import Profile

DISPUTE_OUTCOMES = {"FAVOUR_COMPLAINANT", "FAVOUR_RESPONDENT", "SPLIT", "NO_FAULT"}
SCAM_OUTCOMES = {"FRAUD_CONFIRMED", "NOT_FRAUD"}
UNDECIDED = (
    Case.Status.OPEN,
    Case.Status.TRIAGE,
    Case.Status.AWAITING_RESPONSE,
    Case.Status.INVESTIGATING,
    Case.Status.DECISION_PENDING,
)


def move(case: Case, status: str, actor, data: dict | None = None) -> Case:
    case.status = status
    case.save(update_fields=["status", "updated_at"])
    record_event(case, f"STATUS_{status}", actor, data or {}, Visibility.PARTIES)
    notify(
        case.complainant,
        "case.status",
        {"number": case.number, "status": status.lower().replace("_", " ")},
        {"case_id": case.pk},
    )
    return case


def triage(case: Case, staff) -> Case:
    if case.status not in (Case.Status.OPEN, Case.Status.TRIAGE):
        raise RuleBroken("Only new cases can be triaged.")
    case.assigned_to = case.assigned_to or staff
    case.save(update_fields=["assigned_to", "updated_at"])
    if case.respondent_id:
        cache.delete(hold_key(case.respondent_id))
    return move(case, Case.Status.TRIAGE, staff)


def request_response(case: Case, staff) -> Case:
    if case.kind != Case.Kind.DISPUTE or case.status not in (Case.Status.TRIAGE, Case.Status.INVESTIGATING):
        raise RuleBroken("Responses are requested on disputes in triage.")
    case.response_due_at = timezone.now() + timedelta(hours=settings.DISPUTE_RESPONSE_HOURS)
    case.save(update_fields=["response_due_at", "updated_at"])
    notify(
        case.respondent,
        "case.response_requested",
        {"number": case.number, "hours": settings.DISPUTE_RESPONSE_HOURS},
        {"case_id": case.pk},
    )
    return move(case, Case.Status.AWAITING_RESPONSE, staff)


def start_investigation(case: Case, staff) -> Case:
    if case.status not in (Case.Status.TRIAGE, Case.Status.AWAITING_RESPONSE):
        raise RuleBroken("This case cannot move to investigation now.")
    return move(case, Case.Status.INVESTIGATING, staff)


def request_evidence(case: Case, staff, party: Profile, what: str, days: int) -> None:
    due = timezone.localdate() + timedelta(days=days)
    notify(
        party,
        "case.evidence_requested",
        {"number": case.number, "what": what, "due": f"{due:%d %b %Y}"},
        {"case_id": case.pk},
    )
    record_event(
        case,
        "EVIDENCE_REQUESTED",
        staff,
        {"profile_id": party.pk, "what": what, "due": str(due)},
        Visibility.PARTIES,
    )


def loser_of(case: Case):
    if case.outcome == Case.Outcome.FAVOUR_COMPLAINANT:
        return case.respondent
    if case.outcome == Case.Outcome.FAVOUR_RESPONDENT:
        return case.complainant
    return None


def penalise(profile: Profile, case: Case, kind: str) -> None:
    record_penalty_event(profile, kind, case.number)
    transaction.on_commit(lambda: profile_ranking_inputs_changed.send(sender=Case, profile=profile))


def apply_dispute_outcome(case: Case) -> None:
    loser = loser_of(case)
    if loser is not None:
        penalise(loser, case, PenaltyEvent.Kind.LOST_DISPUTE)
    upheld_non_delivery = case.category == "NON_DELIVERY" and case.outcome == Case.Outcome.FAVOUR_COMPLAINANT
    if upheld_non_delivery and case.application_id:
        Application.objects.filter(pk=case.application_id).update(
            outcome=Application.Outcome.ABANDONED, outcome_at=timezone.now()
        )


def apply_scam_outcome(case: Case, staff) -> None:
    if case.outcome != Case.Outcome.FRAUD_CONFIRMED:
        return
    offenders = {profile.pk: profile for profile in case.linked_profiles.all()}
    if case.respondent is not None:
        offenders[case.respondent_id] = case.respondent
    for profile in offenders.values():
        if profile.standing != Profile.Standing.BANNED:
            issue_strike(profile, f"Fraud confirmed in {case.number}", None, staff, confirmed_scam=True)


def check_decision(case: Case, outcome: str, staff) -> None:
    if case.status not in UNDECIDED:
        raise RuleBroken("This case was already decided.")
    allowed = DISPUTE_OUTCOMES if case.kind == Case.Kind.DISPUTE else SCAM_OUTCOMES
    if case.kind == Case.Kind.CLAIM or outcome not in allowed:
        raise RuleBroken("This outcome does not fit the case.")


def decide(case: Case, outcome: str, reason: str, staff, fraud_suspected: bool = False) -> Case:
    check_decision(case, outcome, staff)
    with transaction.atomic():
        case.outcome = outcome
        case.outcome_reason = reason
        case.decided_by = staff
        case.decided_at = timezone.now()
        case.save()
        move(case, Case.Status.DECIDED, staff, {"outcome": outcome, "reason": reason})
        if case.kind == Case.Kind.DISPUTE:
            apply_dispute_outcome(case)
            if fraud_suspected:
                spawn_case(case, Case.Kind.SCAM, staff)
        else:
            apply_scam_outcome(case, staff)
        notify_decision(case)
    return case


def notify_decision(case: Case) -> None:
    for party in (case.complainant, case.respondent if case.kind == Case.Kind.DISPUTE else None):
        if party is not None:
            notify(
                party,
                "case.decided",
                {"number": case.number, "outcome": case.get_outcome_display()},
                {"case_id": case.pk},
            )


def appeal(case: Case, party: Profile, text: str) -> Case:
    if party.pk not in (case.complainant_id, case.respondent_id) or case.kind == Case.Kind.SCAM:
        raise NotAllowed("You cannot appeal this case.")
    if case.status != Case.Status.DECIDED or case.appealed_at:
        raise RuleBroken("This case cannot be appealed.")
    if case.decided_at < timezone.now() - timedelta(days=settings.CASE_APPEAL_DAYS):
        raise RuleBroken("The appeal window has passed.")
    case.appeal_text = text
    case.appealed_at = timezone.now()
    case.save(update_fields=["appeal_text", "appealed_at", "updated_at"])
    record_event(case, "APPEALED", party.account, {"text": text}, Visibility.PARTIES)
    return case


def decide_appeal(case: Case, staff, outcome: str, reason: str) -> Case:
    if not case.appealed_at or case.status != Case.Status.DECIDED:
        raise RuleBroken("There is no open appeal.")
    if staff.pk in (case.decided_by_id, case.assigned_to_id):
        raise NotAllowed("A different investigator must review the appeal.")
    with transaction.atomic():
        changed = outcome != case.outcome
        case.outcome = outcome
        case.outcome_reason = reason
        case.appeal_reviewer = staff
        case.save()
        if changed and case.kind == Case.Kind.DISPUTE:
            apply_dispute_outcome(case)
        record_event(
            case, "APPEAL_DECIDED", staff, {"outcome": outcome, "reason": reason}, Visibility.PARTIES
        )
        close(case, staff)
        notify_decision(case)
    return case


def withdraw(case: Case, complainant: Profile) -> Case:
    if case.complainant_id != complainant.pk or case.status not in UNDECIDED:
        raise RuleBroken("Only the complainant can withdraw an undecided case.")
    case.outcome = Case.Outcome.WITHDRAWN
    case.save(update_fields=["outcome", "updated_at"])
    return close(case, complainant.account)


def close(case: Case, actor) -> Case:
    move(case, Case.Status.CLOSED, actor)
    transaction.on_commit(lambda: case_closed.send(sender=Case, case=case))
    return case


def close_expired_decisions() -> int:
    cutoff = timezone.now() - timedelta(days=settings.CASE_APPEAL_DAYS)
    expired = Case.objects.filter(
        status=Case.Status.DECIDED, decided_at__lte=cutoff, appealed_at__isnull=True
    )
    count = 0
    for case in expired.select_related("complainant"):
        with transaction.atomic():
            close(case, None)
        count += 1
    return count


def watch_deadlines() -> int:
    now = timezone.now()
    missed = list(
        Case.objects.filter(status=Case.Status.AWAITING_RESPONSE, response_due_at__lte=now).select_related(
            "complainant"
        )
    )
    for case in missed:
        with transaction.atomic():
            record_event(
                case, "RESPONSE_MISSED", None, {"due": str(case.response_due_at)}, Visibility.PARTIES
            )
            move(case, Case.Status.INVESTIGATING, None)
    overdue = Case.objects.filter(status__in=UNDECIDED, sla_due_at__lte=now).exclude(
        events__kind="SLA_BREACHED"
    )
    for case in overdue:
        record_event(case, "SLA_BREACHED", None, {"due": str(case.sla_due_at)})
    return len(missed)
