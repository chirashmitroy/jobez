from django.db import IntegrityError, transaction

from apps.core.exceptions import RuleBroken
from apps.trust.models import Report
from apps.trust.selectors import credibility_of
from apps.users.models import Profile

REASON_POINTS = {"SCAM": 50, "FAKE_PROFILE": 35, "ABUSE": 30, "SPAM": 20, "OTHER": 10}
OPEN_REPORT_POINTS = 10
OPEN_REPORT_CAP = 50


def report_priority(reason: str, reporter_credibility: float, open_reports_on_target: int) -> int:
    pile_on = min(OPEN_REPORT_POINTS * open_reports_on_target, OPEN_REPORT_CAP)
    return round(REASON_POINTS[reason] + 20 * reporter_credibility + pile_on)


def create_report(
    reporter: Profile, target: Profile, content_type: str, object_id, reason: str, details: str
) -> Report:
    if reporter.pk == target.pk:
        raise RuleBroken("You cannot report yourself.")
    open_reports = Report.objects.filter(target_profile=target, status=Report.Status.OPEN).count()
    try:
        with transaction.atomic():
            return Report.objects.create(
                reporter=reporter,
                target_profile=target,
                content_type=content_type,
                object_id=object_id,
                reason=reason,
                details=details,
                priority=report_priority(reason, credibility_of(reporter), open_reports),
            )
    except IntegrityError as error:
        raise RuleBroken("You already reported this.") from error
