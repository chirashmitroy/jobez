from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.core.signals import profile_banned, profile_ranking_inputs_changed, profile_standing_changed
from apps.notifications.services import notify
from apps.trust.models import Appeal, Report, Strike
from apps.trust.selectors import active_strikes, forget_trust_tier
from apps.users.models import Profile

WARNING_DAYS = 90
RESTRICTION_DAYS = 14
APPEAL_WINDOW_DAYS = 14
STRIKE_MESSAGES = {
    "WARNING": "You received a warning for breaking our rules.",
    "RESTRICTION": "Your account is restricted for 14 days for breaking our rules.",
    "BAN": "Your account was removed for breaking our rules.",
}


def next_level(profile: Profile, confirmed_scam: bool) -> str:
    if confirmed_scam:
        return Strike.Level.BAN
    count = active_strikes(profile).count()
    if count == 0:
        return Strike.Level.WARNING
    if count == 1:
        return Strike.Level.RESTRICTION
    return Strike.Level.BAN


def expiry_for(level: str):
    now = timezone.now()
    if level == Strike.Level.WARNING:
        return now + timedelta(days=WARNING_DAYS)
    if level == Strike.Level.RESTRICTION:
        return now + timedelta(days=RESTRICTION_DAYS)
    return None


def announce_standing(profile: Profile, banned: bool) -> None:
    def send():
        forget_trust_tier(profile.pk)
        profile_standing_changed.send(sender=Profile, profile=profile)
        profile_ranking_inputs_changed.send(sender=Profile, profile=profile)
        if banned:
            profile_banned.send(sender=Profile, profile=profile)

    transaction.on_commit(send)


def apply_level(profile: Profile, strike: Strike) -> None:
    if strike.level == Strike.Level.RESTRICTION:
        profile.standing = Profile.Standing.RESTRICTED
        profile.restricted_until = strike.expires_at
    if strike.level == Strike.Level.BAN:
        profile.standing = Profile.Standing.BANNED
        profile.restricted_until = None
        profile.account.is_active = False
        profile.account.save(update_fields=["is_active"])
    profile.save(update_fields=["standing", "restricted_until", "updated_at"])


def issue_strike(
    profile: Profile, reason: str, report: Report | None, staff, confirmed_scam: bool = False
) -> Strike:
    with transaction.atomic():
        profile = Profile.objects.select_for_update().select_related("account").get(pk=profile.pk)
        level = next_level(profile, confirmed_scam)
        strike = Strike.objects.create(
            profile=profile,
            level=level,
            reason=reason,
            report=report,
            issued_by=staff,
            expires_at=expiry_for(level),
        )
        apply_level(profile, strike)
        if report is not None:
            Report.objects.filter(pk=report.pk).update(
                status=Report.Status.ACTIONED, handled_by=staff, handled_at=timezone.now()
            )
        append_audit("trust", staff, "strike.issued", strike, {"level": level, "profile_id": profile.pk})
        notify(profile, "trust.strike_issued", {"message": STRIKE_MESSAGES[level]}, {"strike_id": strike.pk})
        announce_standing(profile, banned=level == Strike.Level.BAN)
    return strike


def standing_from_strikes(profile: Profile):
    levels = set(active_strikes(profile).values_list("level", flat=True))
    if Strike.Level.BAN in levels:
        return Profile.Standing.BANNED, None
    restriction = (
        active_strikes(profile).filter(level=Strike.Level.RESTRICTION).order_by("-expires_at").first()
    )
    if restriction is not None:
        return Profile.Standing.RESTRICTED, restriction.expires_at
    return Profile.Standing.NORMAL, None


def restore_standing(profile: Profile) -> None:
    standing, until = standing_from_strikes(profile)
    profile.standing = standing
    profile.restricted_until = until
    profile.save(update_fields=["standing", "restricted_until", "updated_at"])
    if standing != Profile.Standing.BANNED and not profile.account.is_active:
        profile.account.is_active = True
        profile.account.save(update_fields=["is_active"])


def submit_appeal(profile: Profile, strike: Strike, text: str) -> Appeal:
    if strike.profile_id != profile.pk:
        raise RuleBroken("Strike not found.")
    if strike.created_at < timezone.now() - timedelta(days=APPEAL_WINDOW_DAYS):
        raise RuleBroken("The 14-day appeal window has passed.")
    if Appeal.objects.filter(strike=strike).exists():
        raise RuleBroken("You already appealed this strike.")
    appeal = Appeal.objects.create(strike=strike, text=text)
    append_audit("trust", profile.account, "appeal.submitted", appeal, {"strike_id": strike.pk})
    return appeal


def decide_appeal(appeal: Appeal, overturn: bool, staff) -> Appeal:
    if appeal.status != Appeal.Status.OPEN:
        raise RuleBroken("This appeal was already decided.")
    with transaction.atomic():
        profile = (
            Profile.objects.select_for_update().select_related("account").get(pk=appeal.strike.profile_id)
        )
        appeal.status = Appeal.Status.OVERTURNED if overturn else Appeal.Status.UPHELD
        appeal.decided_by = staff
        appeal.decided_at = timezone.now()
        appeal.save()
        if overturn:
            Strike.objects.filter(pk=appeal.strike_id).update(is_active=False)
            restore_standing(profile)
            announce_standing(profile, banned=False)
        append_audit("trust", staff, "appeal.decided", appeal, {"status": appeal.status})
        notify(profile, "trust.appeal_decided", {"outcome": appeal.status.lower()}, {"appeal_id": appeal.pk})
    return appeal


def expire_strikes() -> int:
    now = timezone.now()
    expired = Strike.objects.filter(is_active=True, expires_at__lte=now)
    profile_ids = set(expired.values_list("profile_id", flat=True))
    expired.update(is_active=False)
    lapsed = Profile.objects.filter(standing=Profile.Standing.RESTRICTED, restricted_until__lte=now)
    profile_ids |= set(lapsed.values_list("pk", flat=True))
    for profile in Profile.objects.filter(pk__in=profile_ids).select_related("account"):
        with transaction.atomic():
            restore_standing(profile)
            announce_standing(profile, banned=False)
    return len(profile_ids)


def lift_strikes(profile: Profile, staff, reason: str) -> int:
    with transaction.atomic():
        profile = Profile.objects.select_for_update().select_related("account").get(pk=profile.pk)
        lifted = Strike.objects.filter(profile=profile, is_active=True).update(is_active=False)
        restore_standing(profile)
        append_audit("trust", staff, "strikes.lifted", profile, {"count": lifted, "reason": reason})
        announce_standing(profile, banned=False)
    return lifted
