from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.cases.models import Case
from apps.core.audit import append_audit
from apps.privacy.models import LegalHold
from apps.users.models import Profile


def held_profile_ids() -> set:
    return set(LegalHold.objects.filter(released_at__isnull=True).values_list("profile_id", flat=True))


def is_held(profile: Profile) -> bool:
    return LegalHold.objects.filter(profile=profile, released_at__isnull=True).exists()


def place_hold(profile: Profile, reason: str, staff=None, case: Case | None = None) -> LegalHold | None:
    try:
        with transaction.atomic():
            hold = LegalHold.objects.create(profile=profile, case=case, reason=reason[:300], placed_by=staff)
    except IntegrityError:
        return None
    append_audit(
        "privacy",
        staff,
        "legal_hold.placed",
        profile,
        {"case_id": case.pk if case else None, "reason": reason},
    )
    return hold


def hold_for_case(case: Case, profile_ids: list) -> None:
    for profile in Profile.objects.filter(pk__in=profile_ids):
        place_hold(profile, f"Case {case.number}", None, case)


def schedule_case_release(case: Case) -> int:
    release_after = timezone.now() + timedelta(days=settings.POST_CASE_HOLD_DAYS)
    return LegalHold.objects.filter(case=case, released_at__isnull=True).update(release_after=release_after)


def release_hold(hold: LegalHold, staff, reason: str) -> LegalHold:
    hold.released_at = timezone.now()
    hold.released_by = staff
    hold.release_reason = reason[:300]
    hold.save(update_fields=["released_at", "released_by", "release_reason"])
    append_audit(
        "privacy", staff, "legal_hold.released", hold.profile, {"hold_id": hold.pk, "reason": reason}
    )
    return hold


def release_expired_holds() -> list:
    due = LegalHold.objects.select_related("profile").filter(
        released_at__isnull=True, release_after__lte=timezone.now()
    )
    released = [release_hold(hold, None, "Post-case hold period ended") for hold in due]
    return [hold.profile_id for hold in released]
