from datetime import timedelta

from django.utils import timezone

from apps.interactions.models import Application
from apps.interactions.services import decide_application
from apps.market.models import ProfileSkill
from apps.ranking.services.maintenance import confirm_ring
from apps.ranking.services.stats import recompute_stats
from apps.sandbox.demo.history import make_history, ratings_with_average
from apps.sandbox.demo.people import add_area
from apps.trust.models import Flag, Strike
from apps.verification.models import Credential, SkillAssessment
from apps.verification.services.digilocker import fetch_documents, import_documents
from apps.verification.services.skills import refresh_skill_flags

VETERAN_YEARS = {"Carpentry": 8, "Interior Design": 6, "AutoCAD": 5}
PRO_YEARS = {"Carpentry": 6, "Interior Design": 4, "AutoCAD": 3}
PERSONA_NAMES = {
    "omkar",
    "varun",
    "neha",
    "bhavin",
    "chetan",
    "riya",
    "farhan",
    "rohan",
    "ravi",
    "wasim",
    "faisal",
    "rekha",
    "manoj",
    "sameer",
    "arjun",
    "kunal",
}
SAMEER_NOTE = "Please pay the registration fee first. WhatsApp me on 98765 43210 to confirm."


def veteran(show, key, first, last, km, bearing=45):
    person = show.worker(key, first, last, km, bearing, 15, VETERAN_YEARS, days_old=900, kyc=True)
    show.fit_out_history(person, [5] * 39 + [4], on_time_rate=1.0)
    return person


def nearby_pro(show, key, first, last):
    person = show.worker(key, first, last, 1.5, 120, 10, PRO_YEARS, days_old=500)
    show.fit_out_history(person, [5] * 6 + [4] * 6)
    return person


def make_busy(show, person):
    for index in range(5):
        client = show.pool.credible_client(index)
        project = show.pool.past_project(client, [], 0)
        application = Application.objects.create(project=project, applicant=person, cover_note="Ongoing work")
        decide_application(application, Application.Status.ACCEPTED, client)
        if index == 4:
            Application.objects.filter(pk=application.pk).update(
                decided_at=timezone.now() - timedelta(days=20)
            )
    recompute_stats(person.pk)


def assess(person, skill):
    now = timezone.now()
    SkillAssessment.objects.create(
        profile=person,
        skill=skill,
        status=SkillAssessment.Status.COMPLETED,
        score=82,
        passed=True,
        completed_at=now - timedelta(days=5),
        valid_until=now + timedelta(days=445),
        funding="PURCHASE",
        provider="demo",
    )
    ProfileSkill.objects.filter(profile=person, skill=skill).update(assessed_until=now + timedelta(days=445))


def rising_newcomer(show):
    skills = show.lookups["skills"]
    riya = show.worker(
        "riya", "Riya", "Mehta", 3, 200, 10, {"Carpentry": 3, "AutoCAD": 2}, days_old=20, kyc=True
    )
    assess(riya, skills["Carpentry"])
    assess(riya, skills["AutoCAD"])
    token, _ = fetch_documents(riya, "dummy:Riya Mehta")
    import_documents(riya, token, ["DL-DEGREE"])
    Credential.objects.get(profile=riya, kind="DEGREE").skills.set([skills["Carpentry"]])
    refresh_skill_flags(riya)
    recompute_stats(riya.pk)
    return riya


def bad_record(show):
    rohan = show.worker(
        "rohan", "Rohan", "Desai", 5, 300, 10, {"Carpentry": 10, "Interior Design": 5}, days_old=700
    )
    show.fit_out_history(rohan, [2] * 16 + [3] * 4, abandoned=3)
    strike = Strike.objects.create(
        profile=rohan, level=Strike.Level.RESTRICTION, reason="Repeated no-shows", is_active=False
    )
    created = timezone.now() - timedelta(days=100)
    Strike.objects.filter(pk=strike.pk).update(created_at=created, expires_at=created + timedelta(days=14))
    recompute_stats(rohan.pk)
    return rohan


def review_ring(show):
    ravi = show.worker(
        "ravi", "Ravi", "Joshi", 5, 30, 10, {"Carpentry": 5, "Interior Design": 2}, days_old=300
    )
    show.fit_out_history(ravi, [5] * 6, quality="weak")
    reviewer_ids = list(
        ravi.reviews_received.filter(reviewer__account__email__startswith="weak").values_list(
            "reviewer_id", flat=True
        )
    )
    flag = Flag.objects.create(
        profile=ravi,
        kind=Flag.Kind.REVIEW_RING,
        status=Flag.Status.CONFIRMED,
        details={"reviewer_ids": reviewer_ids, "reviewee_ids": [ravi.pk]},
    )
    confirm_ring(flag)
    return ravi


def excellent(show, key, first, last, km, bearing, radius, **person):
    years = {"Carpentry": 9, "Interior Design": 5, "AutoCAD": 4}
    profile = show.worker(key, first, last, km, bearing, radius, years, days_old=800, **person)
    show.fit_out_history(profile, ratings_with_average(15, 4.8, show.rng))
    return profile


def remote_specialist(show):
    skills = show.lookups["skills"]
    years = {"Carpentry": 2, "Python": 7, "Django": 6, "React": 4}
    rekha = show.worker("rekha", "Rekha", "Nair", None, 0, 0, years, days_old=700, work_mode="REMOTE")
    add_area(rekha, "Surat", (21.1702, 72.8311), 20)
    web = [skills[name] for name in ("Python", "Django", "React")]
    make_history(
        show.pool,
        rekha,
        ratings_with_average(14, 4.8, show.rng),
        "credible",
        web,
        project_type=show.lookups["types"]["Web Development"],
        industry=show.lookups["industries"]["Retail"],
    )
    return rekha


def filler_name(show):
    while True:
        first = show.faker.first_name()
        if first.lower() not in PERSONA_NAMES:
            return first, show.faker.last_name()


def fillers(show, count=25):
    people = []
    for index in range(count):
        first, last = filler_name(show)
        km = round(show.rng.uniform(3, 15), 1)
        profile = show.worker(
            f"filler{index}", first, last, km, show.rng.uniform(0, 360), 15, PRO_YEARS, days_old=600
        )
        completed = show.rng.randint(3, 15)
        show.fit_out_history(profile, ratings_with_average(completed, show.rng.uniform(4.3, 4.7), show.rng))
        people.append(profile)
    return people
