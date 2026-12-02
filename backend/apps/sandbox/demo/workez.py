from apps.interactions.models import Application
from apps.interactions.services import decide_application
from apps.market.models import Project
from apps.sandbox.demo.lookups import seed_lookups
from apps.sandbox.demo.people import SATELLITE, demo_email, make_person
from apps.users.models import Profile

WORKEZ_OWNERS = {
    "shree": ("Hitesh", "Shah"),
    "utsav": ("Pooja", "Desai"),
    "cleanco": ("Imran", "Qureshi"),
    "nutri": ("Kavita", "Joshi"),
    "interiors": ("Varun", "Mehta"),
}
MARKETPLACE_PROVIDER = "farhan"
MARKETPLACE_TITLE = "Showroom fit-out for Varun Interiors"


def owner_profile(key: str) -> Profile:
    found = Profile.objects.filter(account__email=demo_email(f"workez-{key}")).first()
    if found is not None:
        return found
    first, last = WORKEZ_OWNERS[key]
    return make_person(f"workez-{key}", first, last, days_old=120, plan=False)


def accepted_application(client: Profile) -> Application:
    provider = Profile.objects.get(account__email=demo_email(MARKETPLACE_PROVIDER))
    lookups = seed_lookups()
    project, _ = Project.objects.get_or_create(
        owner=client,
        title=MARKETPLACE_TITLE,
        defaults={
            "description": "Fit-out of a 1,200 sq ft furniture showroom with display walls and lighting.",
            "project_type": lookups["types"]["Interior Fit-out"],
            "industry": lookups["industries"]["Retail"],
            "work_mode": Project.WorkMode.ONSITE,
            "latitude": SATELLITE[0],
            "longitude": SATELLITE[1],
            "payment_amount": 250000,
        },
    )
    application, _ = Application.objects.get_or_create(
        project=project, applicant=provider, defaults={"cover_note": "Done six showrooms this year."}
    )
    if application.status != Application.Status.ACCEPTED:
        application = decide_application(application, Application.Status.ACCEPTED, client)
    return application


def person(profile: Profile) -> dict:
    return {"profile_id": profile.pk, "email": profile.account.email, "name": profile.full_name}


def workez_handoff() -> dict:
    owners = {key: owner_profile(key) for key in WORKEZ_OWNERS}
    application = accepted_application(owners["interiors"])
    return {
        "owners": {key: person(profile) for key, profile in owners.items()},
        "provider": person(application.applicant),
        "marketplace": {
            "application_id": application.pk,
            "client_profile_id": owners["interiors"].pk,
            "provider_profile_id": application.applicant_id,
            "project_title": application.project.title,
        },
    }
