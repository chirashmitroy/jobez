from django.db import transaction

from apps.ranking import tasks


def enqueue(task, *args):
    transaction.on_commit(lambda: task.delay(*args))


def on_application_submitted(sender, application, **kwargs):
    enqueue(tasks.score_application_task, application.pk)


def on_application_status_changed(sender, application, viewer=None, **kwargs):
    refresh_applicant = application.applicant_id if application.status == "ACCEPTED" else None
    enqueue(tasks.application_status_task, application.pk, viewer.pk if viewer else None, refresh_applicant)


def on_profile_inputs_changed(sender, profile, **kwargs):
    enqueue(tasks.refresh_profile_task, profile.pk)


def on_project_completed(sender, project, **kwargs):
    enqueue(tasks.project_completed_task, project.pk)


def on_profile_banned(sender, profile, **kwargs):
    enqueue(tasks.close_scores_task, profile.pk)


def on_content_moderated(sender, content_type, object_id, visible, **kwargs):
    if content_type == "APPLICATION":
        enqueue(tasks.refresh_open_flag_task, object_id)


def on_flag_confirmed(sender, flag, **kwargs):
    if flag.kind == "REVIEW_RING":
        enqueue(tasks.confirm_ring_task, flag.pk)
