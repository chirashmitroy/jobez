from datetime import timedelta

from django.utils import timezone

from apps.interactions.models import Application
from apps.interactions.services import complete_project, create_review, decide_application
from apps.market.models import Project, ProjectRequirement
from apps.ranking.services.stats import recompute_stats
from apps.sandbox.demo.people import SATELLITE, make_person, point_at

CLIENT_POOL_SIZE = 12


class ClientPool:
    def __init__(self, lookups, rng, prefix=""):
        self.lookups = lookups
        self.rng = rng
        self.prefix = prefix
        self.credible = []
        self.weak_count = 0
        self.history_count = 0

    def credible_client(self, index: int):
        if not self.credible:
            self.credible = [self.build_credible(number) for number in range(CLIENT_POOL_SIZE)]
        return self.credible[index % len(self.credible)]

    def build_credible(self, number: int):
        client = make_person(
            f"{self.prefix}client{number}", "Client", f"No{number}", days_old=200, kyc=True, plan=False
        )
        owner = make_person(
            f"{self.prefix}client{number}-owner", "Past", f"Owner{number}", days_old=400, plan=False
        )
        for index in range(5):
            project = self.past_project(owner, [], 300 + index)
            Application.objects.create(
                project=project,
                applicant=client,
                status=Application.Status.ACCEPTED,
                cover_note="Past work",
                outcome=Application.Outcome.COMPLETED,
                outcome_at=timezone.now() - timedelta(days=300),
            )
        recompute_stats(client.pk)
        return client

    def weak_client(self):
        self.weak_count += 1
        return make_person(
            f"{self.prefix}weak{self.weak_count}",
            "Weak",
            f"Reviewer{self.weak_count}",
            days_old=5,
            phone=False,
            plan=False,
        )

    def past_project(self, owner, skills, days_ago: int, project_type=None, industry=None):
        self.history_count += 1
        project = Project.objects.create(
            owner=owner,
            title=f"Past project {self.history_count}",
            description="Completed before the demo.",
            project_type=project_type or self.lookups["types"]["Interior Fit-out"],
            industry=industry or self.lookups["industries"]["Retail"],
            work_mode=Project.WorkMode.ONSITE,
            latitude=SATELLITE[0],
            longitude=SATELLITE[1],
            payment_amount=100000,
        )
        ProjectRequirement.objects.bulk_create(
            ProjectRequirement(project=project, skill=skill, is_mandatory=False) for skill in skills
        )
        Project.objects.filter(pk=project.pk).update(
            created_at=timezone.now() - timedelta(days=days_ago + 10)
        )
        return project


def backdate(application: Application, project: Project, days_ago: int) -> None:
    moment = timezone.now() - timedelta(days=days_ago)
    Application.objects.filter(pk=application.pk).update(
        decided_at=moment, outcome_at=moment, created_at=moment
    )
    project.reviews.update(created_at=moment)


def one_past_job(
    pool,
    provider,
    client,
    rating,
    outcome,
    skills,
    days_ago,
    project_type=None,
    industry=None,
    on_time_rate=0.85,
):
    project = pool.past_project(client, skills, days_ago, project_type, industry)
    application = Application.objects.create(project=project, applicant=provider, cover_note="Past work")
    decide_application(application, Application.Status.ACCEPTED, client)
    on_time = pool.rng.random() < on_time_rate if outcome == Application.Outcome.COMPLETED else None
    project = complete_project(
        project,
        client,
        [{"application_id": application.pk, "outcome": outcome, "delivered_on_time": on_time}],
    )
    if rating is not None and outcome == Application.Outcome.COMPLETED:
        create_review(project, client, provider, rating, "Demo review")
    backdate(application, project, days_ago)


def make_history(
    pool, provider, ratings, reviewer_quality, skills, abandoned=0, days_ago_range=(30, 400), **kinds
):
    low, high = days_ago_range
    for index, rating in enumerate(ratings):
        client = pool.credible_client(index) if reviewer_quality == "credible" else pool.weak_client()
        days_ago = pool.rng.randint(low, high)
        one_past_job(pool, provider, client, rating, Application.Outcome.COMPLETED, skills, days_ago, **kinds)
    for index in range(abandoned):
        client = pool.credible_client(index + 3)
        days_ago = pool.rng.randint(10, 60)
        one_past_job(pool, provider, client, None, Application.Outcome.ABANDONED, skills, days_ago, **kinds)
    recompute_stats(provider.pk)


def ratings_with_average(count: int, average: float, rng) -> list:
    fives = round(count * (average - 4))
    ratings = [5] * fives + [4] * (count - fives)
    rng.shuffle(ratings)
    return ratings


def far_point(km: float, bearing: float):
    return point_at(SATELLITE, km, bearing)
