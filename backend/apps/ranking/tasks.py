from celery import shared_task

from apps.market.models import Project
from apps.ranking.services import maintenance, scores
from apps.trust.models import Flag


@shared_task(queue="scoring")
def score_application_task(application_id):
    scores.score_and_save(application_id)


@shared_task(queue="scoring")
def refresh_profile_task(profile_id):
    maintenance.refresh_and_rescore(profile_id)


@shared_task(queue="scoring")
def application_status_task(application_id, viewer_id, refresh_applicant_id=None):
    scores.refresh_open_flag(application_id)
    scores.log_status_event(application_id, viewer_id)
    if refresh_applicant_id is not None:
        maintenance.refresh_and_rescore(refresh_applicant_id)


@shared_task(queue="scoring")
def refresh_open_flag_task(application_id):
    scores.refresh_open_flag(application_id)


@shared_task(queue="scoring")
def close_scores_task(profile_id):
    scores.close_scores_of(profile_id)


@shared_task(queue="scoring")
def project_completed_task(project_id):
    scores.log_outcome_events(project_id)
    project = Project.objects.filter(pk=project_id).first()
    if project is None:
        return
    for applicant_id in project.applications.filter(status="ACCEPTED").values_list("applicant_id", flat=True):
        maintenance.refresh_and_rescore(applicant_id)


@shared_task(queue="scoring")
def rescore_project_task(project_id, after_id=0):
    scored_ids = scores.rescore_project(project_id, after_id)
    if scored_ids:
        rescore_project_task.delay(project_id, scored_ids[-1])


@shared_task(queue="scoring")
def recompute_profile_stats_task():
    return maintenance.recompute_profile_stats_nightly()


@shared_task(queue="scoring")
def refresh_platform_mean_rating_task():
    return maintenance.refresh_platform_mean_rating()


@shared_task(queue="trust")
def detect_review_rings_task():
    return maintenance.detect_review_rings()


@shared_task(queue="scoring")
def confirm_ring_task(flag_id):
    flag = Flag.objects.filter(pk=flag_id, kind=Flag.Kind.REVIEW_RING).first()
    if flag is not None:
        maintenance.confirm_ring(flag)
