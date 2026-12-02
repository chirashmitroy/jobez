from celery import shared_task

from apps.market.models import Project, SavedSearch
from apps.market.selectors import project_matches_query
from apps.market.services import hide_projects_of, set_project_visibility
from apps.notifications.services import notify

CHUNK_SIZE = 1000


@shared_task(queue="alerts")
def send_saved_search_alerts(project_id):
    project = Project.objects.filter(pk=project_id, status=Project.Status.ACTIVE, is_hidden=False).first()
    if project is None:
        return 0
    sent = 0
    searches = (
        SavedSearch.objects.filter(notify=True).exclude(profile_id=project.owner_id).select_related("profile")
    )
    for search in searches.iterator(chunk_size=CHUNK_SIZE):
        if project_matches_query(project, search.query):
            context = {"search": search.name, "project": project.title}
            data = {"project_id": project.pk, "saved_search_id": search.pk}
            if notify(
                search.profile,
                "marketplace.saved_search_match",
                context,
                data,
                f"saved:{search.pk}:{project.pk}",
            ):
                sent += 1
    return sent


@shared_task(queue="trust")
def hide_banned_projects(profile_id):
    return hide_projects_of(profile_id)


@shared_task(queue="trust")
def apply_project_moderation(project_id, visible):
    set_project_visibility(project_id, visible)
