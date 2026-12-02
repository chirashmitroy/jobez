from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.core.signals import (
    application_status_changed,
    application_submitted,
    project_completed,
    review_created,
)
from apps.interactions.models import Application, ProjectPass, Review
from apps.market.models import ProfileSkill, Project
from apps.notifications.services import notify
from apps.trust.selectors import credibility_of
from apps.trust.services.ramp import check_and_count, ensure_not_restricted, record_application_velocity
from apps.trust.services.risk import assess_content, attach_object
from apps.users.models import Profile, WorkArea

BLOCKED_APPLICATION = "Your application could not be sent. Please review our rules."
ALLOWED_MOVES = {
    Application.Status.PENDING: {
        Application.Status.SHORTLISTED,
        Application.Status.ACCEPTED,
        Application.Status.REJECTED,
    },
    Application.Status.SHORTLISTED: {Application.Status.ACCEPTED, Application.Status.REJECTED},
}
FINAL_OUTCOMES = {
    Application.Outcome.COMPLETED,
    Application.Outcome.ABANDONED,
    Application.Outcome.CANCELLED_AFTER_ACCEPT,
}


def check_can_apply(profile: Profile, project: Project) -> None:
    if project.status != Project.Status.ACTIVE or project.is_hidden:
        raise RuleBroken("This project is not open for applications.")
    if project.owner_id == profile.pk:
        raise RuleBroken("You cannot apply to your own project.")
    if Application.objects.filter(project=project, applicant=profile).exists():
        raise RuleBroken("You already applied to this project.")
    if ProjectPass.objects.filter(project=project, profile=profile).exists():
        raise RuleBroken("You passed on this project.")
    if project.work_mode == Project.WorkMode.ONSITE and not WorkArea.objects.filter(profile=profile).exists():
        raise RuleBroken("Add a work area to apply to on-site projects")


def quote_ratio(quoted_amount, budget):
    if not quoted_amount or not budget:
        return None
    return float(quoted_amount) / float(budget)


def apply_to_project(profile: Profile, project: Project, data: dict) -> Application:
    check_can_apply(profile, project)
    ensure_not_restricted(profile)
    check_and_count(profile, "apply")
    record_application_velocity(profile)
    extra = {"quote_ratio": quote_ratio(data.get("quoted_amount"), project.payment_amount)}
    result = assess_content(profile, "APPLICATION", None, data["cover_note"], extra)
    if result.decision == "BLOCK":
        raise RuleBroken(BLOCKED_APPLICATION)
    try:
        with transaction.atomic():
            application = Application.objects.create(
                project=project,
                applicant=profile,
                cover_note=data["cover_note"],
                quoted_amount=data.get("quoted_amount"),
                timeline_days=data.get("timeline_days"),
                is_hidden=result.decision == "HOLD",
            )
            attach_object(result.assessment, application.pk)
            Project.objects.filter(pk=project.pk).update(applicant_count=F("applicant_count") + 1)
            append_audit(f"project:{project.pk}", profile.account, "application.submitted", application, {})
            after_submit(application)
    except IntegrityError as error:
        raise RuleBroken("You already applied to this project.") from error
    return application


def after_submit(application: Application) -> None:
    transaction.on_commit(lambda: application_submitted.send(sender=Application, application=application))
    if not application.is_hidden:
        context = {"applicant": application.applicant.full_name, "project": application.project.title}
        notify(
            application.project.owner,
            "marketplace.new_application",
            context,
            {"application_id": application.pk},
        )


def pass_project(profile: Profile, project: Project) -> ProjectPass:
    if Application.objects.filter(project=project, applicant=profile).exists():
        raise RuleBroken("You already applied to this project.")
    project_pass, _ = ProjectPass.objects.get_or_create(profile=profile, project=project)
    return project_pass


def decide_application(application: Application, new_status: str, owner: Profile) -> Application:
    with transaction.atomic():
        application = (
            Application.objects.select_for_update()
            .select_related("project", "applicant")
            .get(pk=application.pk)
        )
        if new_status not in ALLOWED_MOVES.get(application.status, set()):
            raise RuleBroken("This application cannot move to that status.")
        old_status = application.status
        application.status = new_status
        application.decided_at = timezone.now()
        application.save(update_fields=["status", "decided_at", "updated_at"])
        append_audit(
            f"project:{application.project_id}",
            owner.account,
            "application.decided",
            application,
            {"from": old_status, "to": new_status},
        )
        context = {"project": application.project.title, "status": new_status.lower()}
        notify(
            application.applicant,
            "marketplace.application_status",
            context,
            {"application_id": application.pk},
        )
        transaction.on_commit(
            lambda: application_status_changed.send(sender=Application, application=application, viewer=owner)
        )
    return application


def complete_project(project: Project, owner: Profile, outcomes: list) -> Project:
    with transaction.atomic():
        project = Project.objects.select_for_update().get(pk=project.pk)
        if project.status not in (Project.Status.ACTIVE, Project.Status.NEGOTIATING):
            raise RuleBroken("This project cannot be completed.")
        accepted = {item.pk: item for item in project.applications.filter(status=Application.Status.ACCEPTED)}
        given = {item["application_id"]: item for item in outcomes}
        if set(given) != set(accepted):
            raise RuleBroken("Give an outcome for every accepted application.")
        now = timezone.now()
        for application_id, item in given.items():
            if item["outcome"] not in FINAL_OUTCOMES:
                raise RuleBroken("Unknown outcome.")
            application = accepted[application_id]
            application.outcome = item["outcome"]
            application.outcome_at = now
            application.delivered_on_time = item.get("delivered_on_time")
            application.save(update_fields=["outcome", "outcome_at", "delivered_on_time", "updated_at"])
        project.status = Project.Status.COMPLETED
        project.save(update_fields=["status", "updated_at"])
        append_audit(
            f"project:{project.pk}", owner.account, "project.completed", project, {"outcomes": outcomes}
        )
        transaction.on_commit(lambda: project_completed.send(sender=Project, project=project))
    return project


def review_counterpart(project: Project, reviewer: Profile, reviewee: Profile) -> Application:
    accepted = project.applications.filter(status=Application.Status.ACCEPTED)
    if reviewer.pk == project.owner_id:
        application = accepted.filter(applicant=reviewee).first()
    elif reviewee.pk == project.owner_id:
        application = accepted.filter(applicant=reviewer).first()
    else:
        application = None
    if application is None:
        raise RuleBroken("You can only review the people you worked with on this project.")
    return application


def mark_platform_verified(
    project: Project, application: Application, reviewee: Profile, rating: int
) -> None:
    provider_reviewed = reviewee.pk == application.applicant_id
    if provider_reviewed and application.outcome == Application.Outcome.COMPLETED and rating >= 4:
        skill_ids = project.requirements.values_list("skill_id", flat=True)
        ProfileSkill.objects.filter(profile=reviewee, skill_id__in=skill_ids).update(platform_verified=True)


def create_review(
    project: Project, reviewer: Profile, reviewee: Profile, rating: int, comment: str
) -> Review:
    if project.status != Project.Status.COMPLETED:
        raise RuleBroken("Reviews open when the project is completed.")
    application = review_counterpart(project, reviewer, reviewee)
    try:
        with transaction.atomic():
            review = Review.objects.create(
                project=project,
                reviewer=reviewer,
                reviewee=reviewee,
                rating=rating,
                comment=comment,
                reviewer_credibility=credibility_of(reviewer),
            )
            mark_platform_verified(project, application, reviewee, rating)
            notify(
                reviewee, "marketplace.review_received", {"project": project.title}, {"review_id": review.pk}
            )
            transaction.on_commit(lambda: review_created.send(sender=Review, review=review, profile=reviewee))
    except IntegrityError as error:
        raise RuleBroken("You already reviewed this person for this project.") from error
    return review


def record_payment_note(application: Application, note: str, author: Profile) -> Application:
    application.payment_status_note = note
    application.save(update_fields=["payment_status_note", "updated_at"])
    append_audit(
        f"project:{application.project_id}", author.account, "application.payment_note", application, {}
    )
    return application


def set_application_visibility(application_id: int, visible: bool) -> None:
    Application.objects.filter(pk=application_id).update(is_hidden=not visible, updated_at=timezone.now())


def hide_applications_of(profile_id: int) -> int:
    return Application.objects.filter(applicant_id=profile_id).update(
        is_hidden=True, updated_at=timezone.now()
    )


def recent_contacts_of(profile_id: int, days: int = 90):
    since = timezone.now() - timedelta(days=days)
    as_applicant = Application.objects.filter(applicant_id=profile_id, created_at__gte=since).values(
        "project__owner_id"
    )
    as_owner = Application.objects.filter(project__owner_id=profile_id, created_at__gte=since).values(
        "applicant_id"
    )
    ids = {row["project__owner_id"] for row in as_applicant} | {row["applicant_id"] for row in as_owner}
    return Profile.objects.filter(pk__in=ids - {profile_id})
