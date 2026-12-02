from datetime import timedelta

from django.conf import settings
from django.db.models import Count
from django.db.models.functions import TruncWeek
from django.utils import timezone

from apps.privacy.models import PersonalDataAccess, Processor, RetentionRule
from apps.privacy.services.consent import consent_complete, current_notice
from apps.privacy.services.erasure import pending_erasure
from apps.users.models import Profile


def notice_payload(notice) -> dict | None:
    if notice is None:
        return None
    return {
        "version": notice.version,
        "url": notice.url,
        "summary": notice.summary,
        "effective_at": notice.effective_at,
    }


def privacy_session_status(profile: Profile) -> dict:
    required = not consent_complete(profile)
    return {
        "consent_required": required,
        "notice": notice_payload(current_notice()) if required else None,
        "erasure_pending": pending_erasure(profile) is not None,
    }


def privacy_info() -> dict:
    notice = current_notice()
    return {
        "notice": notice_payload(notice),
        "grievance_officer": {
            "name": settings.GRIEVANCE_OFFICER_NAME,
            "contact": settings.GRIEVANCE_OFFICER_CONTACT,
        },
        "processors": list(
            Processor.objects.order_by("name").values("name", "purpose", "data_shared", "location")
        ),
        "retention": list(
            RetentionRule.objects.filter(is_active=True)
            .order_by("key")
            .values("key", "description", "keep_days", "action")
        ),
    }


def access_without_case_report(weeks: int = 4) -> list:
    since = timezone.now() - timedelta(weeks=weeks)
    return list(
        PersonalDataAccess.objects.filter(case__isnull=True, at__gte=since)
        .annotate(week=TruncWeek("at"))
        .values("account_id", "account__email", "week")
        .annotate(views=Count("id"))
        .order_by("-week", "-views")
    )
