from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.cases.models import Case, CaseLink, CaseSequence, Visibility
from apps.cases.services.events import record_event
from apps.cases.snapshot_tasks import take_snapshot_task
from apps.core.exceptions import RuleBroken
from apps.core.signals import case_opened, case_parties_added
from apps.interactions.models import Application
from apps.notifications.services import notify
from apps.trust.models import Flag
from apps.trust.services.risk import hold_new_content
from apps.users.models import Account, Profile

MONEY_CATEGORIES = {
    "NON_PAYMENT",
    "NON_DELIVERY",
    "ADVANCE_FEE_FRAUD",
    "IMPERSONATION",
    "FAKE_PROJECT",
    "PHISHING",
}
FRAUD_CATEGORIES = {"ADVANCE_FEE_FRAUD", "IMPERSONATION", "FAKE_PROJECT", "PHISHING"}
OPEN_STATUSES = [status for status in Case.Status if status not in (Case.Status.DECIDED, Case.Status.CLOSED)]
MIN_SUMMARY = 100
TRIAGE_HOLD_SECONDS = 7 * 86400
INVESTIGATOR = "INVESTIGATOR"


def allocate_case_number() -> str:
    year = timezone.localdate().year
    sequence, _ = CaseSequence.objects.select_for_update().get_or_create(year=year)
    sequence.last_number += 1
    sequence.save(update_fields=["last_number"])
    return f"CASE-{year}-{sequence.last_number:06d}"


def respondent_is_suspicious(respondent: Profile | None) -> bool:
    if respondent is None:
        return False
    open_scam = Case.objects.filter(
        kind=Case.Kind.SCAM, respondent=respondent, status__in=OPEN_STATUSES
    ).exists()
    return open_scam or Flag.objects.filter(profile=respondent, status=Flag.Status.OPEN).exists()


def priority_for(kind: str, category: str, amount, respondent) -> str:
    if respondent_is_suspicious(respondent):
        return Case.Priority.CRITICAL
    if category in FRAUD_CATEGORIES or (amount and amount >= settings.HIGH_AMOUNT_THRESHOLD):
        return Case.Priority.HIGH
    if kind in (Case.Kind.CLAIM, Case.Kind.DISPUTE) and amount:
        return Case.Priority.NORMAL
    return Case.Priority.LOW


def check_common(data: dict, staff_created: bool) -> None:
    if not staff_created and len(data["summary"]) < MIN_SUMMARY:
        raise RuleBroken(f"Describe what happened in at least {MIN_SUMMARY} characters.")
    if data["category"] in MONEY_CATEGORIES and not data.get("amount_involved"):
        raise RuleBroken("Enter the amount involved.")
    if data["incident_date"] > timezone.localdate():
        raise RuleBroken("The incident date cannot be in the future.")


def dispute_window_open(application: Application) -> bool:
    started = application.outcome_at or application.decided_at or application.created_at
    return started >= timezone.now() - timedelta(days=settings.DISPUTE_WINDOW_DAYS)


def check_dispute(complainant: Profile, application: Application | None) -> Profile:
    if application is None or application.status != Application.Status.ACCEPTED:
        raise RuleBroken("Disputes need an accepted application.")
    owner_id = application.project.owner_id
    if complainant.pk not in (owner_id, application.applicant_id):
        raise RuleBroken("You can only dispute your own engagements.")
    if Case.objects.filter(
        kind=Case.Kind.DISPUTE, application=application, status__in=OPEN_STATUSES
    ).exists():
        raise RuleBroken("A dispute is already open for this engagement.")
    if not dispute_window_open(application):
        raise RuleBroken(f"Disputes must be opened within {settings.DISPUTE_WINDOW_DAYS} days.")
    return application.applicant if complainant.pk == owner_id else application.project.owner


def least_busy_investigator():
    investigators = Account.objects.filter(groups__name=INVESTIGATOR, is_active=True)
    open_case_filter = Q(cases_assigned__status__in=OPEN_STATUSES)
    return (
        investigators.annotate(load=Count("cases_assigned", filter=open_case_filter))
        .order_by("load", "id")
        .first()
    )


def create_case(complainant: Profile, respondent, kind: str, data: dict, staff=None) -> Case:
    amount = data.get("amount_involved")
    priority = priority_for(kind, data["category"], amount, respondent)
    application = data.get("application")
    case = Case.objects.create(
        number=allocate_case_number(),
        kind=kind,
        priority=priority,
        complainant=complainant,
        respondent=respondent,
        project=data.get("project") or (application.project if application else None),
        application=application,
        category=data["category"],
        incident_date=data["incident_date"],
        amount_involved=amount,
        summary=data["summary"],
        cybercell_ack_number=data.get("cybercell_ack_number", ""),
        sla_due_at=timezone.now() + timedelta(hours=settings.CASE_SLA_HOURS[priority]),
        legal_hold=kind in (Case.Kind.SCAM, Case.Kind.CLAIM),
    )
    record_event(
        case, "OPENED", staff or complainant.account, {"kind": kind, "priority": priority}, Visibility.PARTIES
    )
    return case


def after_open(case: Case) -> None:
    party_ids = [profile_id for profile_id in (case.complainant_id, case.respondent_id) if profile_id]
    transaction.on_commit(lambda: case_opened.send(sender=Case, case=case, profile_ids=party_ids))
    transaction.on_commit(lambda: take_snapshot_task.delay(case.pk))
    notify(case.complainant, "case.opened", {"number": case.number}, {"case_id": case.pk})
    if case.kind == Case.Kind.DISPUTE and case.respondent_id:
        notify(case.respondent, "case.dispute_opened", {"number": case.number}, {"case_id": case.pk})
    if case.kind == Case.Kind.SCAM and case.respondent_id and case.priority == Case.Priority.CRITICAL:
        hold_new_content(case.respondent_id, TRIAGE_HOLD_SECONDS)
    investigator = least_busy_investigator()
    if investigator is not None:
        case.assigned_to = investigator
        case.status = Case.Status.TRIAGE
        case.save(update_fields=["assigned_to", "status", "updated_at"])
        record_event(case, "ASSIGNED", None, {"investigator_id": investigator.pk})


def open_case(complainant: Profile, kind: str, data: dict) -> Case:
    check_common(data, staff_created=False)
    respondent = data.get("respondent")
    if kind == Case.Kind.DISPUTE:
        respondent = check_dispute(complainant, data.get("application"))
        data["project"] = data["application"].project
    elif kind != Case.Kind.SCAM:
        raise RuleBroken("Use the claim form to file a claim.")
    if respondent is not None and respondent.pk == complainant.pk:
        raise RuleBroken("You cannot open a case against yourself.")
    with transaction.atomic():
        case = create_case(complainant, respondent, kind, data)
        after_open(case)
    return case


def link_cases(source: Case, target: Case, relation: str) -> CaseLink:
    link, _ = CaseLink.objects.get_or_create(
        from_case=source, to_case=target, defaults={"relation": relation}
    )
    return link


def spawn_case(source: Case, kind: str, staff, respondent=None, summary: str = "") -> Case:
    data = {
        "category": source.category,
        "incident_date": source.incident_date,
        "amount_involved": source.amount_involved,
        "summary": summary or f"Spawned from {source.number}: {source.summary}"[:5000],
        "project": source.project,
        "application": source.application,
        "cybercell_ack_number": source.cybercell_ack_number,
    }
    with transaction.atomic():
        case = create_case(source.complainant, respondent or source.respondent, kind, data, staff)
        link_cases(source, case, CaseLink.Relation.SPAWNED)
        record_event(source, "CASE_SPAWNED", staff, {"case_id": case.pk, "kind": kind})
        after_open(case)
    return case


def escalate_report(report, staff) -> Case:
    data = {
        "category": Case.Category.OTHER,
        "incident_date": timezone.localdate(report.created_at),
        "amount_involved": None,
        "summary": report.details or f"Escalated from report {report.pk}",
    }
    with transaction.atomic():
        case = create_case(report.reporter, report.target_profile, Case.Kind.SCAM, data, staff)
        record_event(case, "ESCALATED_FROM_REPORT", staff, {"report_id": report.pk})
        after_open(case)
    return case


def add_linked_profiles(case: Case, profiles: list, staff=None) -> None:
    case.linked_profiles.add(*profiles)
    profile_ids = [profile.pk for profile in profiles]
    record_event(case, "LINKED_PROFILES_ADDED", staff, {"profile_ids": profile_ids})
    transaction.on_commit(lambda: case_parties_added.send(sender=Case, case=case, profile_ids=profile_ids))
