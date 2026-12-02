from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median
from types import SimpleNamespace

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from apps.interactions.models import Application, Review
from apps.market.models import Project
from apps.ranking.components import bayesian_rating, decay, penalty_points, reviewer_credibility
from apps.ranking.config import load_config
from apps.ranking.facts import stats_of, stats_values
from apps.ranking.models import PenaltyEvent, ProfileStats
from apps.trust.models import Strike, TrackRecord
from apps.users.models import Profile

SIGNIFICANT_CHANGE = 0.01


@dataclass
class BadOutcome:
    kind: str
    at: datetime


def credibility_now(reviewer: Profile) -> float:
    stats = stats_of(reviewer)
    if stats is not None:
        return stats.credibility
    age_days = (timezone.now() - reviewer.account.date_joined).days
    return reviewer_credibility(reviewer.phone_verified, reviewer.kyc_verified, 0, age_days, False)


def weighted_ratings(profile: Profile, params: dict, now) -> tuple[float, float, int]:
    reviews = Review.objects.filter(reviewee=profile).select_related(
        "reviewer__account", "reviewer__ranking_stats"
    )
    rating_sum = 0.0
    weight_sum = 0.0
    count = 0
    for review in reviews:
        weight = credibility_now(review.reviewer) * decay(
            (now - review.created_at).days, params["review_half_life_days"]
        )
        rating_sum += weight * review.rating
        weight_sum += weight
        count += 1
    return rating_sum, weight_sum, count


def outcome_counts(profile: Profile) -> dict:
    mine = Application.objects.filter(applicant=profile)
    return {
        "completed_count": mine.filter(outcome=Application.Outcome.COMPLETED).count(),
        "abandoned_count": mine.filter(outcome=Application.Outcome.ABANDONED).count(),
        "cancelled_after_accept_count": mine.filter(
            outcome=Application.Outcome.CANCELLED_AFTER_ACCEPT
        ).count(),
        "timed_count": mine.filter(delivered_on_time__isnull=False).count(),
        "on_time_count": mine.filter(delivered_on_time=True).count(),
    }


def domain_counts(profile: Profile, field: str) -> dict:
    rows = (
        Application.objects.filter(applicant=profile, outcome=Application.Outcome.COMPLETED)
        .values(f"project__{field}")
        .annotate(total=Count("id"))
    )
    return {str(row[f"project__{field}"]): row["total"] for row in rows}


def engagement_counts(profile: Profile, now) -> dict:
    accepted = Application.objects.filter(applicant=profile, status=Application.Status.ACCEPTED)
    return {
        "active_engagements": accepted.exclude(project__status=Project.Status.COMPLETED).count(),
        "recent_wins_7d": accepted.filter(decided_at__gte=now - timedelta(days=7)).count(),
    }


def bad_outcomes(profile: Profile) -> list:
    rows = Application.objects.filter(
        applicant=profile,
        outcome__in=[Application.Outcome.ABANDONED, Application.Outcome.CANCELLED_AFTER_ACCEPT],
        outcome_at__isnull=False,
    ).values_list("outcome", "outcome_at")
    events = PenaltyEvent.objects.filter(profile=profile).values_list("kind", "created_at")
    return [BadOutcome(kind, at) for kind, at in list(rows) + list(events)]


def penalty_for(profile: Profile, params: dict, now) -> float:
    strikes = Strike.objects.filter(
        profile=profile, level__in=[Strike.Level.WARNING, Strike.Level.RESTRICTION]
    )
    return penalty_points(list(strikes), bad_outcomes(profile), now, params)


def changed_enough(before: dict, after: dict) -> bool:
    for key in ("penalty_points", "weighted_rating_sum", "weighted_rating_count"):
        old, new = before.get(key) or 0, after.get(key) or 0
        if abs(new - old) > SIGNIFICANT_CHANGE * max(abs(old), 1):
            return True
    return False


def write_track_record(profile: Profile, stats: ProfileStats, params: dict) -> None:
    ratings = SimpleNamespace(
        weighted_rating_sum=stats.weighted_rating_sum, weighted_rating_count=stats.weighted_rating_count
    )
    TrackRecord.objects.update_or_create(
        profile=profile,
        defaults={
            "completed_projects": stats.completed_count,
            "rating": bayesian_rating(ratings, params),
            "credibility": stats.credibility,
        },
    )


def recompute_stats(profile_id: int) -> bool:
    now = timezone.now()
    params = load_config(None)["params"]
    with transaction.atomic():
        profile = Profile.objects.select_related("account").get(pk=profile_id)
        stats, _ = ProfileStats.objects.select_for_update().get_or_create(profile=profile)
        before = stats_values(stats)
        rating_sum, weight_sum, review_count = weighted_ratings(profile, params, now)
        stats.weighted_rating_sum = rating_sum
        stats.weighted_rating_count = weight_sum
        stats.review_count = review_count
        for name, value in {**outcome_counts(profile), **engagement_counts(profile, now)}.items():
            setattr(stats, name, value)
        stats.industry_counts = domain_counts(profile, "industry_id")
        stats.type_counts = domain_counts(profile, "project_type_id")
        stats.penalty_points = penalty_for(profile, params, now)
        age_days = (now - profile.account.date_joined).days
        stats.credibility = reviewer_credibility(
            profile.phone_verified, profile.kyc_verified, stats.completed_count, age_days, stats.ring_flagged
        )
        stats.recomputed_at = now
        stats.save()
        write_track_record(profile, stats, params)
    return changed_enough(before, stats_values(stats))


def set_reply_minutes(profile_id: int, minutes: list) -> None:
    stats, _ = ProfileStats.objects.get_or_create(profile_id=profile_id)
    stats.avg_reply_minutes = median(minutes) if minutes else None
    stats.save(update_fields=["avg_reply_minutes"])


def record_penalty_event(profile: Profile, kind: str, reference: str) -> None:
    PenaltyEvent.objects.get_or_create(profile=profile, kind=kind, reference=reference)
