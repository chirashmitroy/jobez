from celery import shared_task

from apps.interactions.services import hide_applications_of, recent_contacts_of, set_application_visibility
from apps.trust.services.moderation import warn_contacts_of_banned
from apps.users.models import Profile


@shared_task(queue="trust")
def cascade_ban_to_applications(profile_id):
    hide_applications_of(profile_id)
    banned = Profile.objects.filter(pk=profile_id).first()
    if banned is None:
        return 0
    return warn_contacts_of_banned(banned, recent_contacts_of(profile_id))


@shared_task(queue="trust")
def apply_application_moderation(application_id, visible):
    set_application_visibility(application_id, visible)
