from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from apps.trust.models import Flag, Report, RiskAssessment, RiskRule, Strike, TrackRecord
from apps.trust.scoring import Rule
from apps.users.models import Profile

RULES_CACHE_KEY = "trust:risk_rules"
RULES_CACHE_SECONDS = 300
TIER_CACHE_SECONDS = 300
NEW_ACCOUNT_DAYS = 7
DEFAULT_CREDIBILITY = 0.2


def active_rules() -> list:
    rules = cache.get(RULES_CACHE_KEY)
    if rules is None:
        rows = RiskRule.objects.filter(is_active=True).values_list("kind", "pattern", "is_regex", "points")
        rules = [Rule(kind, pattern.lower(), is_regex, points) for kind, pattern, is_regex, points in rows]
        cache.set(RULES_CACHE_KEY, rules, RULES_CACHE_SECONDS)
    return rules


def forget_rules() -> None:
    cache.delete(RULES_CACHE_KEY)


def account_is_new(profile: Profile) -> bool:
    return profile.account.date_joined > timezone.now() - timedelta(days=NEW_ACCOUNT_DAYS)


def track_record(profile: Profile) -> TrackRecord | None:
    return TrackRecord.objects.filter(profile=profile).first()


def compute_trust_tier(profile: Profile) -> str:
    if profile.standing == Profile.Standing.RESTRICTED:
        return "RESTRICTED"
    if account_is_new(profile) or not profile.phone_verified:
        return "NEW"
    record = track_record(profile)
    proven = record is not None and record.completed_projects >= 3 and record.rating >= 4.0
    if profile.kyc_verified or proven:
        return "TRUSTED"
    return "ESTABLISHED"


def trust_tier(profile: Profile) -> str:
    key = f"trust_tier:{profile.pk}"
    tier = cache.get(key)
    if tier is None:
        tier = compute_trust_tier(profile)
        cache.set(key, tier, TIER_CACHE_SECONDS)
    return tier


def forget_trust_tier(profile_id: int) -> None:
    cache.delete(f"trust_tier:{profile_id}")


def credibility_of(profile: Profile) -> float:
    record = track_record(profile)
    return record.credibility if record else DEFAULT_CREDIBILITY


def active_strikes(profile: Profile):
    now = timezone.now()
    return Strike.objects.filter(profile=profile, is_active=True).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    )


def ramp_limit(tier: str, action: str) -> int:
    return settings.TRUST_RAMP_LIMITS[action][tier]


def moderation_queue(limit: int = 100) -> dict:
    reports = Report.objects.filter(status=Report.Status.OPEN).order_by("-priority", "created_at")[:limit]
    held = RiskAssessment.objects.filter(decision="HOLD", reviewed_at__isnull=True).order_by("created_at")[
        :limit
    ]
    flags = Flag.objects.filter(status=Flag.Status.OPEN).order_by("created_at")[:limit]
    return {
        "reports": list(reports.select_related("reporter", "target_profile")),
        "held_content": list(held.select_related("author")),
        "flags": list(flags.select_related("profile")),
    }
