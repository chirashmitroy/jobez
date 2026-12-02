from datetime import timedelta

from django.db.models import Avg, Count, F
from django.utils import timezone

from apps.interactions.models import Application, Review
from apps.ranking.config import forget_configs
from apps.ranking.models import ProfileStats, RankingConfig
from apps.ranking.services.scores import rescore_profile
from apps.ranking.services.stats import recompute_stats
from apps.trust.models import Flag, Strike
from apps.trust.services.ramp import open_flag
from apps.users.models import Profile

RING_WINDOW_DAYS = 90
RING_MIN_PROJECTS = 3
YOUNG_ACCOUNT_DAYS = 60
BURST_WINDOW_DAYS = 30
BURST_MIN_REVIEWS = 3
LOW_CREDIBILITY = 0.4
SLICE_COUNT = 30


def refresh_and_rescore(profile_id: int) -> None:
    recompute_stats(profile_id)
    rescore_profile(profile_id)


def active_profile_ids(now) -> set:
    since = now - timedelta(days=1)
    applied = Application.objects.filter(updated_at__gte=since).values_list("applicant_id", flat=True)
    reviewed = Review.objects.filter(created_at__gte=since).values_list("reviewee_id", flat=True)
    struck = Strike.objects.filter(updated_at__gte=since).values_list("profile_id", flat=True)
    return set(applied) | set(reviewed) | set(struck)


def nightly_profile_ids(now) -> set:
    slice_index = now.timetuple().tm_yday % SLICE_COUNT
    rolling = (
        Profile.objects.annotate(slot=F("id") % SLICE_COUNT)
        .filter(slot=slice_index)
        .values_list("id", flat=True)
    )
    return active_profile_ids(now) | set(rolling)


def recompute_profile_stats_nightly() -> int:
    refreshed = 0
    for profile_id in sorted(nightly_profile_ids(timezone.now())):
        if recompute_stats(profile_id):
            rescore_profile(profile_id)
        refreshed += 1
    return refreshed


def refresh_platform_mean_rating() -> float | None:
    mean = Review.objects.aggregate(mean=Avg("rating"))["mean"]
    if mean is None:
        return None
    clamped = round(min(4.5, max(3.5, mean)), 3)
    config = RankingConfig.objects.filter(project_type__isnull=True, is_active=True).first()
    if config is not None:
        config.params = {**config.params, "platform_mean_rating": clamped}
        config.save(update_fields=["params", "updated_at"])
        forget_configs()
    return clamped


def suspicious_pair(first: Profile, second: Profile, now) -> bool:
    young = now - timedelta(days=YOUNG_ACCOUNT_DAYS)
    both_young = first.account.date_joined > young and second.account.date_joined > young
    neither_kyc = not first.kyc_verified and not second.kyc_verified
    return both_young or neither_kyc


def flag_ring(reviewer_ids: list, reviewee_ids: list, reason: str) -> None:
    profile = Profile.objects.get(pk=reviewee_ids[0])
    details = {"reviewer_ids": sorted(reviewer_ids), "reviewee_ids": sorted(reviewee_ids), "reason": reason}
    open_flag(profile, Flag.Kind.REVIEW_RING, details, f"ring:{sorted(set(reviewer_ids + reviewee_ids))}")


def detect_mutual_rings(now) -> int:
    recent = Review.objects.filter(created_at__gte=now - timedelta(days=RING_WINDOW_DAYS))
    pairs = recent.values("reviewer_id", "reviewee_id").annotate(projects=Count("project", distinct=True))
    counts = {(row["reviewer_id"], row["reviewee_id"]): row["projects"] for row in pairs}
    flagged = 0
    for (reviewer_id, reviewee_id), projects in counts.items():
        mutual = min(projects, counts.get((reviewee_id, reviewer_id), 0))
        if reviewer_id > reviewee_id or mutual < RING_MIN_PROJECTS:
            continue
        first, second = Profile.objects.select_related("account").filter(pk__in=[reviewer_id, reviewee_id])
        if suspicious_pair(first, second, now):
            flag_ring([reviewer_id, reviewee_id], [reviewer_id, reviewee_id], "Mutual reviews")
            flagged += 1
    return flagged


def detect_review_bursts(now) -> int:
    burst = Review.objects.filter(
        created_at__gte=now - timedelta(days=BURST_WINDOW_DAYS),
        rating=5,
        reviewer_credibility__lt=LOW_CREDIBILITY,
    )
    rows = burst.values("reviewee_id").annotate(total=Count("id")).filter(total__gte=BURST_MIN_REVIEWS)
    for row in rows:
        reviewer_ids = list(
            burst.filter(reviewee_id=row["reviewee_id"]).values_list("reviewer_id", flat=True)
        )
        flag_ring(reviewer_ids, [row["reviewee_id"]], "Five-star burst from low-credibility reviewers")
    return len(rows)


def detect_review_rings() -> int:
    now = timezone.now()
    return detect_mutual_rings(now) + detect_review_bursts(now)


def confirm_ring(flag: Flag) -> None:
    reviewer_ids = flag.details.get("reviewer_ids", [])
    reviewee_ids = flag.details.get("reviewee_ids", [])
    for profile_id in reviewer_ids:
        ProfileStats.objects.get_or_create(profile_id=profile_id)
    ProfileStats.objects.filter(profile_id__in=reviewer_ids).update(ring_flagged=True)
    for profile_id in reviewer_ids:
        recompute_stats(profile_id)
    for profile_id in reviewee_ids:
        refresh_and_rescore(profile_id)
