from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.interactions.models import Application
from apps.market.models import Project
from apps.ranking.config import load_config
from apps.ranking.facts import build_applicant_facts, build_project_facts, build_proposal_facts
from apps.ranking.models import ApplicationScore, RankingEvent
from apps.ranking.reasons import build_reasons
from apps.ranking.scoring import score

OPEN_STATUSES = (Application.Status.PENDING, Application.Status.SHORTLISTED)
BATCH_SIZE = 500
STATUS_EVENTS = {
    Application.Status.SHORTLISTED: RankingEvent.Kind.SHORTLIST,
    Application.Status.ACCEPTED: RankingEvent.Kind.ACCEPT,
    Application.Status.REJECTED: RankingEvent.Kind.REJECT,
}


def rising_count_key(project_id: int) -> str:
    return f"rising_count:{project_id}"


def application_is_open(application: Application) -> bool:
    return application.status in OPEN_STATUSES and not application.is_hidden


def score_values(application, project_facts, applicant_facts, cfg) -> dict:
    proposal = build_proposal_facts(application)
    result = score(project_facts, applicant_facts, proposal, cfg)
    return {
        "project_id": application.project_id,
        "eligible": result.eligible,
        "ineligible_reason": result.ineligible_reason,
        "is_open": application_is_open(application),
        "is_rising": result.is_rising,
        "fit": result.fit,
        "reputation": result.reputation,
        "proximity": result.proximity,
        "verification": result.verification,
        "proposal": result.proposal,
        "responsiveness": result.responsiveness,
        "bonus": result.bonus,
        "penalty": result.penalty,
        "dampener": result.dampener,
        "final_score": result.final_score,
        "distance_km": result.distance_km,
        "reasons": build_reasons(result, project_facts, applicant_facts, proposal, cfg["params"]),
        "config_version": cfg["version"],
        "scored_at": timezone.now(),
    }


def save_score(application, project_facts, applicant_facts, cfg) -> ApplicationScore:
    values = score_values(application, project_facts, applicant_facts, cfg)
    saved, _ = ApplicationScore.objects.update_or_create(application=application, defaults=values)
    cache.delete(rising_count_key(application.project_id))
    return saved


def score_and_save(application_id: int) -> ApplicationScore | None:
    application = (
        Application.objects.select_related("project")
        .prefetch_related("project__requirements")
        .filter(pk=application_id)
        .first()
    )
    if application is None:
        return None
    cfg = load_config(application.project.project_type_id)
    return save_score(
        application,
        build_project_facts(application.project),
        build_applicant_facts(application.applicant_id),
        cfg,
    )


def rescore_profile(profile_id: int) -> int:
    applications = (
        Application.objects.filter(
            applicant_id=profile_id, status__in=OPEN_STATUSES, project__status=Project.Status.ACTIVE
        )
        .select_related("project")
        .prefetch_related("project__requirements")
        .order_by("id")
    )
    applicant_facts = build_applicant_facts(profile_id)
    count = 0
    for application in applications.iterator(chunk_size=BATCH_SIZE):
        cfg = load_config(application.project.project_type_id)
        save_score(application, build_project_facts(application.project), applicant_facts, cfg)
        count += 1
    return count


def rescore_project(project_id: int, after_id: int = 0, limit: int = 2000) -> list:
    project = Project.objects.prefetch_related("requirements").get(pk=project_id)
    project_facts = build_project_facts(project)
    cfg = load_config(project.project_type_id)
    applications = list(
        Application.objects.filter(project=project, status__in=OPEN_STATUSES, pk__gt=after_id).order_by("id")[
            :limit
        ]
    )
    for application in applications:
        save_score(application, project_facts, build_applicant_facts(application.applicant_id), cfg)
    return [application.pk for application in applications]


def refresh_open_flag(application_id: int) -> None:
    application = Application.objects.filter(pk=application_id).first()
    if application is None:
        return
    ApplicationScore.objects.filter(application=application).update(is_open=application_is_open(application))
    cache.delete(rising_count_key(application.project_id))


def close_scores_of(profile_id: int) -> int:
    return ApplicationScore.objects.filter(application__applicant_id=profile_id).update(is_open=False)


def log_event(application: Application, kind: str, viewer_id=None, position=None) -> None:
    current = (
        ApplicationScore.objects.filter(application=application)
        .values("final_score", "config_version")
        .first()
    )
    RankingEvent.objects.create(
        project_id=application.project_id,
        viewer_id=viewer_id,
        application=application,
        kind=kind,
        position=position,
        final_score=current["final_score"] if current else None,
        config_version=current["config_version"] if current else None,
    )


def log_status_event(application_id: int, viewer_id) -> None:
    application = Application.objects.filter(pk=application_id).first()
    if application is not None and application.status in STATUS_EVENTS:
        log_event(application, STATUS_EVENTS[application.status], viewer_id)


def log_outcome_events(project_id: int) -> None:
    kinds = {
        Application.Outcome.COMPLETED: RankingEvent.Kind.OUTCOME_COMPLETED,
        Application.Outcome.ABANDONED: RankingEvent.Kind.OUTCOME_ABANDONED,
    }
    for application in Application.objects.filter(project_id=project_id, outcome__in=list(kinds)):
        log_event(application, kinds[application.outcome])


def log_impressions(scores: list, viewer_id: int, first_position: int) -> None:
    events = [
        RankingEvent(
            project_id=item.project_id,
            viewer_id=viewer_id,
            application_id=item.application_id,
            kind=RankingEvent.Kind.IMPRESSION,
            position=first_position + index,
            final_score=item.final_score,
            config_version=item.config_version,
        )
        for index, item in enumerate(scores)
    ]
    transaction.on_commit(lambda: RankingEvent.objects.bulk_create(events))
