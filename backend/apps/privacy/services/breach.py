from django.db import transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.notifications.services import notify
from apps.privacy.models import Breach
from apps.users.models import Profile


def record_breach(staff, data: dict) -> Breach:
    breach = Breach.objects.create(owner=staff, **data)
    append_audit("privacy", staff, "breach.recorded", breach, {"severity": breach.severity})
    return breach


def request_breach_notice(breach: Breach, staff, profile_ids: list) -> Breach:
    if breach.users_notified_at:
        raise RuleBroken("Affected users were already notified.")
    breach.notice_requested_by = staff
    breach.notice_profile_ids = sorted(set(profile_ids))
    breach.save(update_fields=["notice_requested_by", "notice_profile_ids", "updated_at"])
    append_audit(
        "privacy", staff, "breach.notice_requested", breach, {"profiles": len(breach.notice_profile_ids)}
    )
    return breach


def approve_breach_notice(breach: Breach, approver) -> int:
    if breach.notice_requested_by_id is None or breach.users_notified_at:
        raise RuleBroken("There is no notice waiting for approval.")
    if breach.notice_requested_by_id == approver.pk:
        raise NotAllowed("A second person must approve the breach notice.")
    with transaction.atomic():
        profiles = list(Profile.objects.filter(pk__in=breach.notice_profile_ids))
        for profile in profiles:
            notify(
                profile,
                "privacy.breach_notice",
                {"description": breach.description},
                {"breach_id": breach.pk},
                f"breach:{breach.pk}",
            )
        breach.users_notified_at = timezone.now()
        breach.save(update_fields=["users_notified_at", "updated_at"])
        append_audit("privacy", approver, "breach.users_notified", breach, {"profiles": len(profiles)})
    return len(profiles)
