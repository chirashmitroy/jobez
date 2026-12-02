from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.utils import timezone

from apps.core.geo import haversine_km
from apps.market.filters import FILTER_KEYS, ProjectFilter
from apps.market.models import Industry, Project, ProjectType, Skill
from apps.users.models import Profile

MAX_NEAR_RESULTS = 500
LOOKUP_CACHE_SECONDS = 3600


def feed_queryset(profile: Profile):
    return (
        Project.objects.filter(status=Project.Status.ACTIVE, is_hidden=False)
        .exclude(owner=profile)
        .exclude(passes__profile=profile)
        .exclude(applications__applicant=profile)
        .select_related("project_type", "industry", "owner")
        .prefetch_related("requirements__skill")
        .order_by("-created_at", "-id")
    )


def filtered_feed(profile: Profile, params) -> ProjectFilter:
    return ProjectFilter(params, queryset=feed_queryset(profile))


def projects_within(projects, lat: float, lng: float, radius_km: float) -> list:
    nearby = []
    for project in projects[:MAX_NEAR_RESULTS]:
        if project.latitude is None or project.longitude is None:
            continue
        distance = haversine_km(lat, lng, project.latitude, project.longitude)
        if distance <= radius_km:
            project.distance_km = round(distance, 2)
            nearby.append(project)
    return sorted(nearby, key=lambda project: (project.distance_km, -project.pk))


def is_new(project: Project) -> bool:
    return project.created_at >= timezone.now() - timedelta(days=settings.NEW_PROJECT_DAYS)


def visible_project(profile: Profile, project_id: int):
    project = (
        Project.objects.select_related("project_type", "industry", "owner")
        .prefetch_related("requirements__skill")
        .filter(pk=project_id)
        .first()
    )
    if project is None:
        return None
    if project.owner_id == profile.pk:
        return project
    if project.is_hidden or project.status == Project.Status.DRAFT:
        return None
    return project


def projects_of(owner: Profile):
    return (
        Project.objects.filter(owner=owner)
        .select_related("project_type", "industry", "owner")
        .prefetch_related("requirements__skill")
        .order_by("-created_at", "-id")
    )


def cached_lookup(key: str, build):
    data = cache.get(key)
    if data is None:
        data = build()
        cache.set(key, data, LOOKUP_CACHE_SECONDS)
    return data


def lookup_rows(model) -> list:
    if model is Skill:
        return list(Skill.objects.order_by("name").values("id", "name", "slug", "category", "is_technical"))
    return list(model.objects.order_by("name").values("id", "name", "slug"))


def lookup(model) -> list:
    return cached_lookup(f"lookup:{model._meta.model_name}", lambda: lookup_rows(model))


LOOKUP_MODELS = {"skills": Skill, "project-types": ProjectType, "industries": Industry}


def saved_query_is_valid(query) -> bool:
    if not isinstance(query, dict) or not set(query) <= FILTER_KEYS - {"recommended"}:
        return False
    if any(not isinstance(value, str | int | float | bool) for value in query.values()):
        return False
    return ProjectFilter(query, queryset=Project.objects.none()).is_valid()


def project_matches_query(project: Project, query: dict) -> bool:
    project_filter = ProjectFilter(query, queryset=Project.objects.filter(pk=project.pk))
    if not project_filter.is_valid() or not project_filter.qs.exists():
        return False
    point = project_filter.near_point()
    if point is None:
        return True
    return bool(projects_within([project], point[0], point[1], project_filter.radius()))


RECOMMENDED_CANDIDATES = 200
COMPATIBLE_WORK_MODES = {
    "REMOTE": ["REMOTE", "HYBRID"],
    "ONSITE": ["ONSITE", "HYBRID"],
    "BOTH": ["REMOTE", "ONSITE", "HYBRID"],
}


def recommended_candidates(profile: Profile):
    skill_ids = list(profile.skills.values_list("skill_id", flat=True))
    return (
        feed_queryset(profile)
        .filter(work_mode__in=COMPATIBLE_WORK_MODES[profile.work_mode])
        .annotate(
            matched=Count("requirements", filter=Q(requirements__skill_id__in=skill_ids), distinct=True)
        )
        .filter(matched__gt=0)
        .order_by("-matched", "-created_at", "-id")[:RECOMMENDED_CANDIDATES]
    )


def skill_matched_feed(profile: Profile) -> list:
    return list(recommended_candidates(profile))
