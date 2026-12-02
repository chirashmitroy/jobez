from types import SimpleNamespace

from django.conf import settings
from django.core.cache import cache

from apps.interactions.models import Application
from apps.market.models import ProfileSkill, Project
from apps.market.selectors import recommended_candidates
from apps.ranking.components import bayesian_rating, nearest_area, proximity_score, skill_score
from apps.ranking.config import load_config
from apps.ranking.facts import build_applicant_facts, build_project_facts, stats_of
from apps.ranking.models import ApplicationScore
from apps.ranking.services.scores import rising_count_key
from apps.users.models import Profile
from apps.verification.models import Credential

RISING_COUNT_SECONDS = 60
RECOMMENDED_SECONDS = 300
PAGE_SIZE = 20
SCORE_RELATIONS = ("application__applicant", "application__applicant__ranking_stats")


def open_eligible_scores(project: Project):
    return ApplicationScore.objects.filter(project=project, eligible=True, is_open=True)


def cached_rising_count(project: Project) -> int:
    key = rising_count_key(project.pk)
    count = cache.get(key)
    if count is None:
        count = open_eligible_scores(project).filter(is_rising=True).count()
        cache.set(key, count, RISING_COUNT_SECONDS)
    return count


def ranked_page(project, page, size, rising_share):
    base = open_eligible_scores(project).select_related(*SCORE_RELATIONS)
    order = ("-final_score", "id")
    start = (page - 1) * size
    if not project.rising_talent_enabled:
        return list(base.order_by(*order)[start : start + size])
    rising_per_page = round(size * rising_share)
    rising_total = cached_rising_count(project)
    rising_before = min(rising_total, (page - 1) * rising_per_page)
    rising_items = list(
        base.filter(is_rising=True).order_by(*order)[rising_before : rising_before + rising_per_page]
    )
    normal_before = start - rising_before
    normal_items = list(
        base.filter(is_rising=False).order_by(*order)[
            normal_before : normal_before + size - len(rising_items)
        ]
    )
    return sorted(rising_items + normal_items, key=lambda item: (-item.final_score, item.id))


def scores_with_status(project: Project, status: str, page: int, size: int = PAGE_SIZE) -> list:
    scores = ApplicationScore.objects.filter(project=project, application__status=status).select_related(
        *SCORE_RELATIONS
    )
    start = (page - 1) * size
    return list(scores.order_by("-final_score", "id")[start : start + size])


def not_eligible_scores(project: Project, page: int, size: int = PAGE_SIZE) -> list:
    scores = ApplicationScore.objects.filter(project=project, eligible=False).select_related(*SCORE_RELATIONS)
    start = (page - 1) * size
    return list(scores.order_by("-final_score", "id")[start : start + size])


def unscored_applications(project: Project, page: int, size: int = PAGE_SIZE) -> list:
    pending = Application.objects.filter(project=project, score__isnull=True, is_hidden=False).select_related(
        "applicant"
    )
    start = (page - 1) * size
    return list(pending.order_by("created_at", "id")[start : start + size])


def score_breakdown(application: Application) -> ApplicationScore | None:
    return ApplicationScore.objects.filter(application=application).first()


def recommended_order(profile: Profile, candidates: list) -> list:
    applicant = build_applicant_facts(profile.pk)
    params = load_config(None)["params"]
    scored = []
    for project in candidates:
        facts = build_project_facts(project)
        skill = skill_score(facts, applicant)
        if facts.work_mode == "REMOTE" or facts.latitude is None:
            value = skill
        else:
            distance, _ = nearest_area(facts, applicant)
            value = 0.7 * skill + 0.3 * proximity_score(distance, params)
        scored.append((value, project.pk))
    scored.sort(key=lambda pair: (-pair[0], -pair[1]))
    return [project_id for _, project_id in scored]


def recommended_feed(profile: Profile) -> list:
    key = f"recommended:{profile.pk}"
    ordered_ids = cache.get(key)
    if ordered_ids is None:
        ordered_ids = recommended_order(profile, list(recommended_candidates(profile)))
        cache.set(key, ordered_ids, RECOMMENDED_SECONDS)
    projects = (
        Project.objects.filter(pk__in=ordered_ids, status=Project.Status.ACTIVE, is_hidden=False)
        .select_related("project_type", "industry", "owner")
        .prefetch_related("requirements__skill")
    )
    by_id = {project.pk: project for project in projects}
    return [by_id[project_id] for project_id in ordered_ids if project_id in by_id]


def public_profile(profile_id: int) -> dict | None:
    profile = Profile.objects.select_related("account", "ranking_stats").filter(pk=profile_id).first()
    if profile is None or not profile.account.is_active:
        return None
    stats = stats_of(profile)
    params = load_config(None)["params"]
    rating = None
    if stats is not None and stats.review_count:
        rating = round(bayesian_rating(stats_as_rating_input(stats), params), 1)
    skills = ProfileSkill.objects.filter(profile=profile).select_related("skill").order_by("skill__name")
    badges = Credential.objects.filter(profile=profile, revoked_at__isnull=True).exclude(badge="NONE")
    return {
        "profile": profile,
        "rating": rating,
        "completed_projects": stats.completed_count if stats else 0,
        "review_count": stats.review_count if stats else 0,
        "skills": list(skills),
        "badges": list(badges.order_by("-verified_at")),
        "fmc_statement": settings.FMC_VERIFIED_STATEMENT,
    }


def stats_as_rating_input(stats):
    return SimpleNamespace(
        weighted_rating_sum=stats.weighted_rating_sum, weighted_rating_count=stats.weighted_rating_count
    )
