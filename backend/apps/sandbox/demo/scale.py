import random
import time
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.utils import timezone
from faker import Faker

from apps.interactions.models import Application
from apps.market.models import ProfileSkill, Project, ProjectRequirement
from apps.ranking.config import load_config
from apps.ranking.facts import ApplicantFacts, Area, ProposalFacts, SkillClaim, build_project_facts
from apps.ranking.models import ApplicationScore, ProfileStats
from apps.ranking.reasons import build_reasons
from apps.ranking.scoring import score
from apps.sandbox.demo.lookups import seed_lookups
from apps.sandbox.demo.people import DEMO_DOMAIN, make_person, point_at
from apps.users.models import Account, Profile, WorkArea

NAVRANGPURA = (23.0365, 72.5611)
LEVEL_FLAGS = {
    "SELF": {},
    "DOCUMENT": {"has_document": True},
    "CONFIRMED": {"has_document": True, "has_confirmed_credential": True},
    "PLATFORM": {"platform_verified": True},
}
SCALE_TITLE = "Load test: citywide electrical contract"


def scale_project(lookups):
    owner = make_person(f"loadtest-owner-{int(time.time())}", "Load", "Owner", days_old=400)
    project = Project.objects.create(
        owner=owner,
        title=SCALE_TITLE,
        description="Synthetic project for performance testing.",
        project_type=lookups["types"]["Electrical Work"],
        industry=lookups["industries"]["Real Estate"],
        deadline=timezone.localdate() + timedelta(days=60),
        work_mode=Project.WorkMode.ONSITE,
        latitude=NAVRANGPURA[0],
        longitude=NAVRANGPURA[1],
        max_distance_km=30,
        payment_amount=500000,
    )
    skills = lookups["skills"]
    ProjectRequirement.objects.create(
        project=project, skill=skills["Electrical Wiring"], is_mandatory=True, min_years=2
    )
    ProjectRequirement.objects.create(project=project, skill=skills["Plumbing"])
    return project


def synthetic_stats(rng):
    completed = rng.choice([0, 0, 0, 1, 2, 3, 5, 8, 12, 20])
    count = completed * rng.uniform(0.4, 0.9)
    return {
        "weighted_rating_sum": count * rng.uniform(3.2, 4.9),
        "weighted_rating_count": count,
        "review_count": completed,
        "completed_count": completed,
        "abandoned_count": rng.choice([0, 0, 0, 0, 1]),
        "timed_count": completed,
        "on_time_count": int(completed * rng.uniform(0.6, 1.0)),
        "active_engagements": rng.choice([0, 0, 1, 2, 4]),
        "recent_wins_7d": rng.choice([0, 0, 1, 3]),
        "penalty_points": rng.choice([0.0] * 9 + [rng.uniform(1, 20)]),
    }


def build_batch(project, batch_start, size, rng, password):
    now = timezone.now()
    accounts = Account.objects.bulk_create(
        Account(email=f"load{batch_start + index}@{DEMO_DOMAIN}", password=password, date_joined=now)
        for index in range(size)
    )
    profiles = Profile.objects.bulk_create(
        Profile(
            account=account,
            first_name="Load",
            last_name=str(batch_start + index),
            phone=f"+91{7000000000 + batch_start + index}",
            phone_verified_at=now,
        )
        for index, account in enumerate(accounts)
    )
    return profiles


def add_batch_details(project, profiles, rng, wiring, plumbing):
    areas, skills, stats, applications, facts = [], [], [], [], []
    for profile in profiles:
        point = point_at(NAVRANGPURA, rng.uniform(0.5, 40), rng.uniform(0, 360))
        radius = rng.choice([5, 10, 15, 25])
        areas.append(
            WorkArea(profile=profile, label="Area", latitude=point[0], longitude=point[1], radius_km=radius)
        )
        level = rng.choice(list(LEVEL_FLAGS))
        years = round(rng.uniform(0, 12), 1)
        skills.append(
            ProfileSkill(profile=profile, skill=wiring, years_experience=years, **LEVEL_FLAGS[level])
        )
        values = synthetic_stats(rng)
        stats.append(ProfileStats(profile=profile, **values))
        quote = rng.uniform(250000, 650000)
        applications.append(
            Application(
                project=project,
                applicant=profile,
                cover_note="Synthetic",
                quoted_amount=quote,
                timeline_days=rng.randint(20, 90),
            )
        )
        facts.append(applicant_facts(profile, point, radius, wiring, years, level, values))
    WorkArea.objects.bulk_create(areas)
    ProfileSkill.objects.bulk_create(skills)
    ProfileStats.objects.bulk_create(stats)
    return Application.objects.bulk_create(applications), facts


def applicant_facts(profile, point, radius, wiring, years, level, values) -> ApplicantFacts:
    return ApplicantFacts(
        id=profile.pk,
        standing="NORMAL",
        work_mode="BOTH",
        phone_verified=True,
        kyc_verified=False,
        skills={wiring.pk: SkillClaim(years, level)},
        areas=[Area(point[0], point[1], radius)],
        credential_levels=[],
        weighted_rating_sum=values["weighted_rating_sum"],
        weighted_rating_count=values["weighted_rating_count"],
        completed=values["completed_count"],
        abandoned=values["abandoned_count"],
        timed=values["timed_count"],
        on_time=values["on_time_count"],
        active_engagements=values["active_engagements"],
        recent_wins_7d=values["recent_wins_7d"],
        penalty_points=values["penalty_points"],
    )


def score_batch(project_facts, cfg, applications, facts):
    now = timezone.now()
    rows = []
    for application, applicant in zip(applications, facts, strict=True):
        proposal = ProposalFacts(float(application.quoted_amount), application.timeline_days)
        result = score(project_facts, applicant, proposal, cfg)
        rows.append(
            ApplicationScore(
                application=application,
                project_id=application.project_id,
                eligible=result.eligible,
                ineligible_reason=result.ineligible_reason,
                is_open=True,
                is_rising=result.is_rising,
                fit=result.fit,
                reputation=result.reputation,
                proximity=result.proximity,
                verification=result.verification,
                proposal=result.proposal,
                responsiveness=result.responsiveness,
                bonus=result.bonus,
                penalty=result.penalty,
                dampener=result.dampener,
                final_score=result.final_score,
                distance_km=result.distance_km,
                reasons=build_reasons(result, project_facts, applicant, proposal, cfg["params"]),
                config_version=cfg["version"],
                scored_at=now,
            )
        )
    ApplicationScore.objects.bulk_create(rows)


def seed_scale(applicants: int, batch: int, report) -> Project:
    rng = random.Random(42)
    Faker.seed(42)
    lookups = seed_lookups()
    project = scale_project(lookups)
    project = Project.objects.prefetch_related("requirements").get(pk=project.pk)
    project_facts = build_project_facts(project)
    cfg = load_config(project.project_type_id)
    password = make_password(None)
    wiring, plumbing = lookups["skills"]["Electrical Wiring"], lookups["skills"]["Plumbing"]
    started = time.monotonic()
    first = Account.objects.filter(email__startswith="load").count()
    for batch_start in range(0, applicants, batch):
        size = min(batch, applicants - batch_start)
        with transaction.atomic():
            profiles = build_batch(project, first + batch_start, size, rng, password)
            applications, facts = add_batch_details(project, profiles, rng, wiring, plumbing)
            score_batch(project_facts, cfg, applications, facts)
        elapsed = time.monotonic() - started
        report(f"{batch_start + size} applicants, {(batch_start + size) / elapsed:.0f} rows per second")
    Project.objects.filter(pk=project.pk).update(applicant_count=applicants)
    return project
