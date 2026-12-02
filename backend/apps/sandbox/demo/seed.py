import random

from django.db import transaction
from django.db.models import Q
from faker import Faker

from apps.billing.models import (
    CouponRedemption,
    CreditNote,
    Invoice,
    LedgerEntry,
    Payment,
    Purchase,
    Refund,
    Subscription,
)
from apps.cases.models import Case, CybercellReferral, Payout
from apps.privacy.models import ConsentRecord, DataRequest
from apps.ranking.services.scores import rescore_project
from apps.ranking.services.stats import recompute_stats
from apps.sandbox.demo import personas
from apps.sandbox.demo.billing_journeys import billing_journeys
from apps.sandbox.demo.case_journeys import dispute_journey, rejected_claims, scam_journey
from apps.sandbox.demo.history import make_history
from apps.sandbox.demo.lookups import seed_lookups
from apps.sandbox.demo.people import DEMO_DOMAIN, add_area
from apps.sandbox.demo.privacy_journeys import consent_everyone, privacy_journeys
from apps.sandbox.demo.showcase import Showcase
from apps.sandbox.demo.staff import make_staff_accounts
from apps.trust.models import RiskAssessment
from apps.users.models import Account, Profile
from apps.verification.models import SkillAssessment, VerificationCase

DEMO_ROLES = {
    "omkar": "Client who owns both showcase projects",
    "varun": "Veteran carpenter (rank 1)",
    "neha": "Nearby pro",
    "riya": "Rising talent",
    "rekha": "Remote developer",
    "sameer": "Scammer (application refused)",
}


def demo_data_exists() -> bool:
    return Account.objects.filter(email__endswith=f"@{DEMO_DOMAIN}").exists()


def reset_case_and_money_data(demo) -> None:
    profiles = Profile.objects.filter(account__in=demo)
    cases = Case.objects.filter(Q(complainant__in=profiles) | Q(respondent__in=profiles))
    Payout.objects.filter(case__in=cases).delete()
    CybercellReferral.objects.filter(case__in=cases).delete()
    cases.delete()
    LedgerEntry.objects.filter(Q(profile__in=profiles) | Q(created_by__in=demo)).delete()
    CreditNote.objects.filter(invoice__profile__in=profiles).delete()
    Invoice.objects.filter(profile__in=profiles).delete()
    Refund.objects.filter(payment__profile__in=profiles).delete()
    CouponRedemption.objects.filter(profile__in=profiles).delete()
    Payment.objects.filter(profile__in=profiles).delete()
    ConsentRecord.objects.filter(profile__in=profiles).delete()
    DataRequest.objects.filter(profile__in=profiles).delete()


def reset_demo_data() -> None:
    erased = Account.objects.filter(email__startswith="deleted+", email__endswith="@invalid.local")
    demo = Account.objects.filter(Q(email__endswith=f"@{DEMO_DOMAIN}") | Q(pk__in=erased))
    with transaction.atomic():
        reset_case_and_money_data(demo)
        VerificationCase.objects.filter(credential__profile__account__in=demo).delete()
        SkillAssessment.objects.filter(profile__account__in=demo).delete()
        Purchase.objects.filter(profile__account__in=demo).delete()
        Subscription.objects.filter(profile__account__in=demo).delete()
        demo.delete()


def build_people(show):
    personas.veteran(show, "varun", "Varun", "Patel", 4)
    bhavin = personas.veteran(show, "bhavin", "Bhavin", "Trivedi", 4, bearing=60)
    personas.make_busy(show, bhavin)
    personas.nearby_pro(show, "neha", "Neha", "Kapadia")
    personas.nearby_pro(show, "chetan", "Chetan", "Rao")
    personas.rising_newcomer(show)
    show.worker("farhan", "Farhan", "Sheikh", 6, 250, 10, {"Carpentry": 2, "Interior Design": 1}, days_old=10)
    personas.bad_record(show)
    personas.review_ring(show)
    personas.excellent(show, "wasim", "Wasim", "Khan", 18, 0, 10)
    faisal = personas.excellent(show, "faisal", "Faisal", "Memon", None, 0, 0)
    add_area(faisal, "Vadodara", (22.3072, 73.1812), 20)
    personas.remote_specialist(show)
    show.worker("manoj", "Manoj", "Kumar", 5, 100, 10, {"Interior Design": 4, "AutoCAD": 3}, days_old=400)
    show.worker("sameer", "Sameer", "Ali", 2, 10, 10, {"Carpentry": 1}, days_old=1)
    return personas.fillers(show)


def build_remote_people(show):
    skills = show.lookups["skills"]
    arjun = show.worker(
        "arjun",
        "Arjun",
        "Iyer",
        None,
        0,
        0,
        {"Python": 3, "Django": 2},
        days_old=30,
        kyc=True,
        work_mode="REMOTE",
    )
    personas.assess(arjun, skills["Python"])
    personas.assess(arjun, skills["Django"])
    recompute_stats(arjun.pk)
    kunal = show.worker(
        "kunal", "Kunal", "Verma", None, 0, 0, {"Python": 5, "Django": 5}, days_old=600, work_mode="REMOTE"
    )
    make_history(
        show.pool,
        kunal,
        [2] * 10,
        "credible",
        [skills["Python"], skills["Django"]],
        project_type=show.lookups["types"]["Web Development"],
    )


def apply_everyone(show, project_a, project_b, filler_people):
    for key, ratio in (("varun", 0.95), ("neha", 1.0), ("bhavin", 0.95), ("chetan", 0.3), ("farhan", 0.9)):
        show.apply(key, project_a, ratio)
    show.apply("riya", project_a, 1.0, timeline=40)
    for key in ("rohan", "ravi", "wasim", "faisal", "rekha", "manoj"):
        show.apply(key, project_a, 1.0)
    show.apply("sameer", project_a, 0.4, note=personas.SAMEER_NOTE)
    for profile in filler_people:
        show.apply(f"filler{filler_people.index(profile)}", project_a, round(show.rng.uniform(0.85, 1.05), 2))
    for key in ("rekha", "arjun", "kunal"):
        show.apply(key, project_b, 1.0, timeline=40)


def seed_case_journeys(show) -> dict:
    staff = make_staff_accounts()
    lookups = show.lookups
    results = {
        "staff": staff,
        "scam": scam_journey(lookups, staff),
        "dispute": dispute_journey(lookups, show.people, staff),
    }
    results["rejected"] = rejected_claims(lookups)
    results["billing"] = billing_journeys(staff)
    people = {**show.people, **results["rejected"]["people"]}
    results["privacy"] = privacy_journeys(people)
    return results


def seed_demo(with_cases: bool = False) -> dict:
    random.seed(42)
    Faker.seed(42)
    show = Showcase(seed_lookups(), random.Random(42))
    show.build_owner()
    project_a = show.build_project_a()
    project_b = show.build_project_b()
    filler_people = build_people(show)
    build_remote_people(show)
    apply_everyone(show, project_a, project_b, filler_people)
    rescore_project(project_a.pk)
    rescore_project(project_b.pk)
    sameer_block = RiskAssessment.objects.filter(author=show.people["sameer"], decision="BLOCK").first()
    journeys = seed_case_journeys(show) if with_cases else None
    consent_everyone(DEMO_DOMAIN)
    return {
        "journeys": journeys,
        "project_a": project_a,
        "project_b": project_b,
        "people": show.people,
        "sameer_refusal": show.results.get("sameer"),
        "sameer_assessment": sameer_block,
    }
