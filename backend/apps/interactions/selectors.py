from apps.interactions.models import Application, Review
from apps.users.models import Profile


def applications_of(applicant: Profile):
    return (
        Application.objects.filter(applicant=applicant)
        .select_related("project")
        .order_by("-created_at", "-id")
    )


def owned_application(owner: Profile, application_id: int):
    return (
        Application.objects.select_related("project", "applicant")
        .filter(pk=application_id, project__owner=owner)
        .first()
    )


def party_application(profile: Profile, application_id: int):
    application = Application.objects.select_related("project", "applicant").filter(pk=application_id).first()
    if application is None:
        return None
    if profile.pk in (application.applicant_id, application.project.owner_id):
        return application
    return None


def reviews_of(reviewee: Profile):
    return (
        Review.objects.filter(reviewee=reviewee)
        .select_related("reviewer", "project")
        .order_by("-created_at", "-id")
    )
