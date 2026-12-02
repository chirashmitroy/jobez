from django.db import transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.core.signals import profile_ranking_inputs_changed
from apps.market.models import ProfileSkill, Project, ProjectRequirement, SavedSearch
from apps.notifications.services import notify
from apps.trust.services.ramp import check_and_count, ensure_not_restricted
from apps.trust.services.risk import assess_content, attach_object
from apps.users.models import Profile

BLOCKED_PROJECT = "This project could not be posted. Please review our posting rules."
PROJECT_FIELDS = (
    "title",
    "description",
    "other_info",
    "project_type",
    "industry",
    "deadline",
    "work_mode",
    "location_name",
    "latitude",
    "longitude",
    "distance_rule",
    "max_distance_km",
    "rising_talent_enabled",
    "payment_amount",
    "currency",
    "payment_terms",
    "terms_and_conditions",
)
EDITABLE_STATUSES = (Project.Status.DRAFT, Project.Status.ACTIVE)


def apply_project_fields(project: Project, data: dict) -> None:
    for field in PROJECT_FIELDS:
        if field in data:
            setattr(project, field, data[field])
    if project.work_mode != Project.WorkMode.REMOTE and (
        project.latitude is None or project.longitude is None
    ):
        raise RuleBroken("On-site and hybrid projects need a location.")


def replace_requirements(project: Project, requirements: list) -> None:
    project.requirements.all().delete()
    ProjectRequirement.objects.bulk_create(
        ProjectRequirement(
            project=project,
            skill_id=item["skill_id"],
            is_mandatory=item["is_mandatory"],
            min_years=item.get("min_years"),
        )
        for item in requirements
    )


def content_text(project: Project) -> str:
    return f"{project.title}\n{project.description}\n{project.other_info}\n{project.payment_terms}"


def assess_project(owner: Profile, project: Project):
    result = assess_content(owner, "PROJECT", project.pk, content_text(project))
    if result.decision == "BLOCK":
        raise RuleBroken(BLOCKED_PROJECT)
    return result


def after_publish(project: Project) -> None:
    from apps.market.tasks import send_saved_search_alerts

    if project.status == Project.Status.ACTIVE and not project.is_hidden:
        transaction.on_commit(lambda: send_saved_search_alerts.delay(project.pk))


def create_project(owner: Profile, data: dict, requirements: list) -> Project:
    ensure_not_restricted(owner)
    check_and_count(owner, "post")
    project = Project(owner=owner, status=data.get("status", Project.Status.ACTIVE))
    apply_project_fields(project, data)
    result = assess_content(owner, "PROJECT", None, content_text(project))
    if result.decision == "BLOCK":
        raise RuleBroken(BLOCKED_PROJECT)
    with transaction.atomic():
        project.is_hidden = result.decision == "HOLD"
        project.save()
        attach_object(result.assessment, project.pk)
        replace_requirements(project, requirements)
        append_audit(
            f"project:{project.pk}", owner.account, "project.created", project, {"status": project.status}
        )
        if project.is_hidden:
            notify(owner, "marketplace.project_held", {"project": project.title}, {"project_id": project.pk})
        after_publish(project)
    return project


def update_project(project: Project, data: dict, requirements: list | None) -> Project:
    if project.status not in EDITABLE_STATUSES:
        raise RuleBroken("This project can no longer be edited.")
    was_visible_active = project.status == Project.Status.ACTIVE and not project.is_hidden
    apply_project_fields(project, data)
    if data.get("status") == Project.Status.ACTIVE:
        project.status = Project.Status.ACTIVE
    with transaction.atomic():
        result = assess_project(project.owner, project)
        project.is_hidden = project.is_hidden or result.decision == "HOLD"
        project.save()
        if requirements is not None:
            replace_requirements(project, requirements)
        append_audit(f"project:{project.pk}", project.owner.account, "project.updated", project, {})
        if not was_visible_active:
            after_publish(project)
    return project


def delete_project(project: Project) -> None:
    if project.status != Project.Status.DRAFT and project.applicant_count > 0:
        raise RuleBroken("Projects with applications cannot be deleted.")
    with transaction.atomic():
        append_audit(
            f"project:{project.pk}", project.owner.account, "project.deleted", None, {"id": project.pk}
        )
        project.delete()


def set_project_visibility(project_id: int, visible: bool) -> None:
    Project.objects.filter(pk=project_id).update(is_hidden=not visible, updated_at=timezone.now())


def hide_projects_of(profile_id: int) -> int:
    return Project.objects.filter(owner_id=profile_id).update(is_hidden=True, updated_at=timezone.now())


def announce_skills_changed(profile: Profile) -> None:
    transaction.on_commit(lambda: profile_ranking_inputs_changed.send(sender=Profile, profile=profile))


def save_profile_skill(profile: Profile, data: dict, existing: ProfileSkill | None = None) -> ProfileSkill:
    with transaction.atomic():
        if existing is None:
            if ProfileSkill.objects.filter(profile=profile, skill=data["skill"]).exists():
                raise RuleBroken("You already added this skill.")
            existing = ProfileSkill(profile=profile, skill=data["skill"])
        existing.years_experience = data.get("years_experience", existing.years_experience)
        existing.save()
        announce_skills_changed(profile)
    return existing


def delete_profile_skill(profile_skill: ProfileSkill) -> None:
    with transaction.atomic():
        profile_skill.delete()
        announce_skills_changed(profile_skill.profile)


def save_saved_search(profile: Profile, data: dict, existing: SavedSearch | None = None) -> SavedSearch:
    search = existing or SavedSearch(profile=profile)
    for field in ("name", "query", "notify"):
        if field in data:
            setattr(search, field, data[field])
    search.save()
    return search
