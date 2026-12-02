from datetime import timedelta
from statistics import median

from django.db.models import Count
from django.utils import timezone

from apps.trust.models import Appeal, Report, RiskAssessment, Strike
from apps.users.models import Profile

MAX_ROWS = 10000


def percent(part: int, whole: int):
    return round(100 * part / whole, 1) if whole else None


def trust_metrics(days: int) -> dict:
    since = timezone.now() - timedelta(days=days)
    active_profiles = Profile.objects.filter(account__is_active=True).count()
    reports = Report.objects.filter(created_at__gte=since)
    handled = reports.filter(handled_at__isnull=False).values_list("created_at", "handled_at")[:MAX_ROWS]
    hours = [(handled_at - created).total_seconds() / 3600 for created, handled_at in handled]
    held = RiskAssessment.objects.filter(decision="HOLD", reviewed_at__gte=since)
    decided_appeals = Appeal.objects.filter(decided_at__gte=since)
    strikes = Strike.objects.filter(created_at__gte=since).values("level").annotate(count=Count("id"))
    return {
        "days": days,
        "reports_per_1000_active": round(1000 * reports.count() / active_profiles, 2)
        if active_profiles
        else None,
        "median_hours_to_action": round(median(hours), 1) if hours else None,
        "hold_confirmed_percent": percent(held.filter(final_decision="BLOCK").count(), held.count()),
        "strikes_by_level": {row["level"]: row["count"] for row in strikes},
        "appeals_overturned_percent": percent(
            decided_appeals.filter(status=Appeal.Status.OVERTURNED).count(), decided_appeals.count()
        ),
    }
