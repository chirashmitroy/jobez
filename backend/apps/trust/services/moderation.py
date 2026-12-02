from django.db import transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.core.signals import content_moderated, flag_confirmed
from apps.notifications.services import notify
from apps.trust.models import Flag, Report, RiskAssessment
from apps.trust.services.strikes import issue_strike
from apps.users.models import Profile

ACTIONS = ("dismiss", "allow", "hide", "strike")


def announce_moderation(content_type: str, object_id, visible: bool) -> None:
    if object_id is None:
        return
    transaction.on_commit(
        lambda: content_moderated.send(
            sender=RiskAssessment, content_type=content_type, object_id=object_id, visible=visible
        )
    )


def decide_held_content(assessment: RiskAssessment, action: str, staff, reason: str) -> None:
    final = {"allow": "ALLOW", "dismiss": "ALLOW", "hide": "BLOCK", "strike": "BLOCK"}[action]
    assessment.final_decision = final
    assessment.reviewed_by = staff
    assessment.reviewed_at = timezone.now()
    assessment.save()
    announce_moderation(assessment.content_type, assessment.object_id, visible=final == "ALLOW")
    if action == "strike":
        issue_strike(assessment.author, reason or "Content broke our rules.", None, staff)


def decide_report(report: Report, action: str, staff, reason: str) -> None:
    if action == "strike":
        confirmed_scam = report.reason == Report.Reason.SCAM
        issue_strike(
            report.target_profile, reason or report.get_reason_display(), report, staff, confirmed_scam
        )
        return
    report.status = Report.Status.DISMISSED if action in ("dismiss", "allow") else Report.Status.ACTIONED
    report.handled_by = staff
    report.handled_at = timezone.now()
    report.save()
    if action == "hide":
        announce_moderation(report.content_type, report.object_id, visible=False)


def decide_flag(flag: Flag, action: str, staff, reason: str) -> None:
    flag.status = Flag.Status.DISMISSED if action in ("dismiss", "allow") else Flag.Status.CONFIRMED
    flag.handled_by = staff
    flag.handled_at = timezone.now()
    flag.save()
    if flag.status == Flag.Status.CONFIRMED:
        transaction.on_commit(lambda: flag_confirmed.send(sender=Flag, flag=flag))
    if action == "strike":
        issue_strike(flag.profile, reason or f"Confirmed {flag.get_kind_display().lower()}.", None, staff)


def decide_queue_item(item, action: str, staff, reason: str = "") -> None:
    if action not in ACTIONS:
        raise RuleBroken("Unknown action.")
    with transaction.atomic():
        if isinstance(item, RiskAssessment):
            decide_held_content(item, action, staff, reason)
        elif isinstance(item, Report):
            decide_report(item, action, staff, reason)
        else:
            decide_flag(item, action, staff, reason)
        append_audit("trust", staff, f"queue.{action}", item, {"reason": reason})


def warn_contacts_of_banned(banned: Profile, contacts) -> int:
    warned = 0
    for contact in contacts:
        if contact.pk == banned.pk:
            continue
        if notify(contact, "trust.ban_cascade", {}, {}, dedupe_key=f"ban:{banned.pk}") is not None:
            warned += 1
    return warned
