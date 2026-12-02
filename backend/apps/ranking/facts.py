from dataclasses import dataclass, field

from django.utils import timezone

from apps.market.models import ProfileSkill
from apps.users.models import Profile, WorkArea
from apps.verification.models import Credential


@dataclass
class Requirement:
    skill_id: int
    is_mandatory: bool
    min_years: float | None


@dataclass
class ProjectFacts:
    id: int
    type_id: int
    industry_id: int
    work_mode: str
    latitude: float | None
    longitude: float | None
    distance_rule: str
    max_distance_km: float
    budget: float | None
    days_left: int | None
    requirements: list[Requirement]


@dataclass
class SkillClaim:
    years: float
    level: str


@dataclass
class Area:
    latitude: float
    longitude: float
    radius_km: float


@dataclass
class ApplicantFacts:
    id: int
    standing: str
    work_mode: str
    phone_verified: bool
    kyc_verified: bool
    skills: dict[int, SkillClaim]
    areas: list[Area]
    credential_levels: list[str]
    weighted_rating_sum: float
    weighted_rating_count: float
    completed: int
    abandoned: int
    timed: int
    on_time: int
    industry_counts: dict[int, int] = field(default_factory=dict)
    type_counts: dict[int, int] = field(default_factory=dict)
    avg_reply_minutes: float | None = None
    active_engagements: int = 0
    recent_wins_7d: int = 0
    penalty_points: float = 0.0
    badges: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class ProposalFacts:
    quoted_amount: float | None
    timeline_days: int | None


def as_float(value):
    return float(value) if value is not None else None


def build_project_facts(project, today=None) -> ProjectFacts:
    today = today or timezone.localdate()
    days_left = (project.deadline - today).days if project.deadline else None
    return ProjectFacts(
        id=project.pk,
        type_id=project.project_type_id,
        industry_id=project.industry_id,
        work_mode=project.work_mode,
        latitude=as_float(project.latitude),
        longitude=as_float(project.longitude),
        distance_rule=project.distance_rule,
        max_distance_km=float(project.max_distance_km),
        budget=as_float(project.payment_amount),
        days_left=days_left,
        requirements=[
            Requirement(item.skill_id, item.is_mandatory, as_float(item.min_years))
            for item in project.requirements.all()
        ],
    )


def stats_of(profile):
    try:
        return profile.ranking_stats
    except Profile.ranking_stats.RelatedObjectDoesNotExist:
        return None


def stats_values(stats) -> dict:
    if stats is None:
        return {
            "weighted_rating_sum": 0.0,
            "weighted_rating_count": 0.0,
            "completed": 0,
            "abandoned": 0,
            "timed": 0,
            "on_time": 0,
        }
    return {
        "weighted_rating_sum": stats.weighted_rating_sum,
        "weighted_rating_count": stats.weighted_rating_count,
        "completed": stats.completed_count,
        "abandoned": stats.abandoned_count,
        "timed": stats.timed_count,
        "on_time": stats.on_time_count,
        "industry_counts": {int(key): value for key, value in stats.industry_counts.items()},
        "type_counts": {int(key): value for key, value in stats.type_counts.items()},
        "avg_reply_minutes": stats.avg_reply_minutes,
        "active_engagements": stats.active_engagements,
        "recent_wins_7d": stats.recent_wins_7d,
        "penalty_points": stats.penalty_points,
    }


def build_applicant_facts(profile_id: int) -> ApplicantFacts:
    profile = Profile.objects.select_related("ranking_stats").get(pk=profile_id)
    stats = stats_of(profile)
    skills = ProfileSkill.objects.filter(profile_id=profile_id)
    areas = WorkArea.objects.filter(profile_id=profile_id).values_list("latitude", "longitude", "radius_km")
    credentials = Credential.objects.filter(profile_id=profile_id, revoked_at__isnull=True).values_list(
        "level", "kind", "badge"
    )
    credentials = list(credentials)
    return ApplicantFacts(
        id=profile.pk,
        standing=profile.standing,
        work_mode=profile.work_mode,
        phone_verified=profile.phone_verified,
        kyc_verified=profile.kyc_verified,
        skills={item.skill_id: SkillClaim(float(item.years_experience), item.level) for item in skills},
        areas=[Area(float(lat), float(lng), float(radius)) for lat, lng, radius in areas],
        credential_levels=[level for level, _, _ in credentials],
        badges=[(kind, badge) for _, kind, badge in credentials if badge != "NONE"],
        **stats_values(stats),
    )


def build_proposal_facts(application) -> ProposalFacts:
    return ProposalFacts(as_float(application.quoted_amount), application.timeline_days)
