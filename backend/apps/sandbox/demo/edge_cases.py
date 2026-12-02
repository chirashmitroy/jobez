import random
from dataclasses import dataclass
from datetime import timedelta

from django.utils import timezone

from apps.interactions.models import Application
from apps.market.models import Project, ProjectRequirement
from apps.ranking.models import ApplicationScore
from apps.ranking.services.scores import rescore_project
from apps.ranking.services.stats import recompute_stats
from apps.sandbox.demo.history import make_history, one_past_job
from apps.sandbox.demo.lookups import seed_lookups
from apps.sandbox.demo.showcase import FIT_OUT_SKILLS, Showcase
from apps.trust.services.strikes import issue_strike
from apps.users.models import WorkArea

LAB_PREFIX = "lab-"
FIT_YEARS = {"Carpentry": 5, "Interior Design": 3, "AutoCAD": 2}


@dataclass
class Check:
    project: str
    rule: str
    expected: str
    actual: str
    passed: bool


class Lab:
    def __init__(self):
        self.show = Showcase(seed_lookups(), random.Random(7), prefix=LAB_PREFIX)
        self.show.people["owner"] = self.person("owner", "Lab", "Owner", None, kyc=True)
        self.checks = []
        self.count = 0

    def person(self, key, first, last, km, radius=15, bearing=45, years=None, **fields):
        fields.setdefault("days_old", 400)
        return self.show.worker(
            f"{LAB_PREFIX}{key}", first, last, km, bearing, radius, years or FIT_YEARS, **fields
        )

    def project(self, title, **fields):
        lookups = self.show.lookups
        values = {
            "owner": self.show.people["owner"],
            "title": f"Lab: {title}",
            "description": f"Edge-case lab project: {title}.",
            "project_type": lookups["types"]["Interior Fit-out"],
            "industry": lookups["industries"]["Retail"],
            "deadline": timezone.localdate() + timedelta(days=30),
            "work_mode": Project.WorkMode.ONSITE,
            "latitude": "23.030000",
            "longitude": "72.517000",
            "distance_rule": Project.DistanceRule.FLEXIBLE,
            "max_distance_km": 25,
            "payment_amount": 100000,
        }
        values.update(fields)
        project = Project.objects.create(**values)
        skills = self.show.lookups["skills"]
        ProjectRequirement.objects.create(project=project, skill=skills["Carpentry"], is_mandatory=True)
        ProjectRequirement.objects.create(project=project, skill=skills["Interior Design"])
        return project

    def apply(self, person, project, ratio=1.0):
        key = f"{LAB_PREFIX}{person.pk}"
        self.show.people[key] = person
        return self.show.apply(key, project, ratio)

    def history(self, person, ratings, **options):
        make_history(self.show.pool, person, ratings, "credible", self.show.skills(FIT_OUT_SKILLS), **options)

    def score(self, application) -> ApplicationScore:
        return ApplicationScore.objects.get(application=application)

    def check(self, project, rule, expected, actual, passed):
        self.checks.append(Check(project.title, rule, expected, actual, bool(passed)))


def describe(score: ApplicationScore) -> str:
    if not score.eligible:
        return f"not eligible ({score.ineligible_reason})"
    return f"eligible, score {score.final_score:.1f}"


def distance_rules(lab: Lab):
    inside = lab.person("inside", "Indu", "Inside", 8, radius=10)
    outside = lab.person("outside", "Omar", "Outside", 12, radius=5)
    lab.history(inside, [5, 5, 4])
    lab.history(outside, [5, 5, 4])
    for rule in ("STRICT", "FLEXIBLE"):
        project = lab.project(f"{rule.title()} distance", distance_rule=rule)
        near, far = lab.apply(inside, project), lab.apply(outside, project)
        rescore_project(project.pk)
        far_score = lab.score(far)
        expected = "not eligible (Outside their own work area)" if rule == "STRICT" else "eligible"
        lab.check(
            project,
            f"{rule}: worker 12 km away whose own radius is 5 km",
            expected,
            describe(far_score),
            far_score.eligible == (rule == "FLEXIBLE"),
        )
        lab.check(
            project,
            f"{rule}: worker 8 km away inside own 10 km radius",
            "eligible",
            describe(lab.score(near)),
            lab.score(near).eligible,
        )


def work_modes(lab: Lab):
    hybrid = lab.project("Hybrid ignores distance", work_mode=Project.WorkMode.HYBRID)
    far_worker = lab.person("hybrid-far", "Hemal", "Far", 60, radius=10)
    far_application = lab.apply(far_worker, hybrid)
    remote = lab.project("Remote project", work_mode=Project.WorkMode.REMOTE, latitude=None, longitude=None)
    onsite_only = lab.person("onsite-only", "Om", "Onsite", 3, work_mode="ONSITE")
    onsite_application = lab.apply(onsite_only, remote)
    rescore_project(hybrid.pk)
    rescore_project(remote.pk)
    far_score = lab.score(far_application)
    lab.check(
        hybrid,
        "HYBRID: worker 60 km away",
        "eligible, lower proximity",
        describe(far_score),
        far_score.eligible and far_score.proximity < 0.2,
    )
    lab.check(
        remote,
        "REMOTE: worker who only works on-site",
        "not eligible (Works on-site only)",
        describe(lab.score(onsite_application)),
        lab.score(onsite_application).ineligible_reason == "Works on-site only",
    )


def changed_after_applying(lab: Lab):
    project = lab.project("Status changes after applying")
    restricted = lab.person("restricted", "Rakesh", "Restricted", 5)
    moved = lab.person("no-area", "Nidhi", "Noarea", 5)
    restricted_application, moved_application = lab.apply(restricted, project), lab.apply(moved, project)
    while restricted.standing == "NORMAL":
        issue_strike(restricted, "Lab: repeated no-shows", None, None)
        restricted.refresh_from_db()
    WorkArea.objects.filter(profile=moved).delete()
    rescore_project(project.pk)
    lab.check(
        project,
        "Worker restricted after applying",
        "not eligible (Account is restricted)",
        describe(lab.score(restricted_application)),
        lab.score(restricted_application).ineligible_reason == "Account is restricted",
    )
    lab.check(
        project,
        "Worker deleted their only work area after applying",
        "not eligible (No work area set)",
        describe(lab.score(moved_application)),
        lab.score(moved_application).ineligible_reason == "No work area set",
    )


def ties_and_reviews(lab: Lab):
    project = lab.project("Ties and review counts")
    twins = [lab.person(f"twin{number}", "Twin", f"No{number}", 6, bearing=90) for number in (1, 2)]
    for twin in twins:
        lab.history(twin, [5, 4, 5, 4], days_ago_range=(100, 100), on_time_rate=1.0)
    one_review = lab.person("one-review", "Ojas", "Onereview", 6, bearing=90, days_old=60)
    lab.history(one_review, [5])
    veteran = lab.person("long-record", "Lata", "Longrecord", 6, bearing=90, days_old=900)
    lab.history(veteran, [5] * 21 + [4] * 9)
    applications = [lab.apply(person, project) for person in [*twins, one_review, veteran]]
    rescore_project(project.pk)
    first, second, single, many = (lab.score(application) for application in applications)
    lab.check(
        project,
        "Two workers with identical records",
        "identical scores",
        f"{first.final_score:.2f} and {second.final_score:.2f}",
        first.final_score == second.final_score,
    )
    lab.check(
        project,
        "One 5-star review vs 30 reviews averaging 4.7",
        "the long record ranks higher",
        f"one review {single.reputation:.2f} reputation, long record {many.reputation:.2f}",
        many.reputation > single.reputation,
    )


def penalties_and_quotes(lab: Lab):
    project = lab.project("Penalty age and quotes")
    recent = lab.person("recent-penalty", "Rina", "Recent", 6)
    old = lab.person("old-penalty", "Oza", "Oldpenalty", 6)
    for person in (recent, old):
        lab.history(person, [5, 5, 4, 5])
    client = lab.show.pool.credible_client(1)
    skills = lab.show.skills(FIT_OUT_SKILLS)
    one_past_job(lab.show.pool, recent, client, None, Application.Outcome.ABANDONED, skills, 10)
    one_past_job(lab.show.pool, old, client, None, Application.Outcome.ABANDONED, skills, 700)
    for person in (recent, old):
        recompute_stats(person.pk)
    fair = lab.person("fair-quote", "Farah", "Fairquote", 6)
    greedy = lab.person("high-quote", "Harsh", "Highquote", 6)
    for person in (fair, greedy):
        lab.history(person, [5, 4, 5])
    recent_app, old_app = lab.apply(recent, project), lab.apply(old, project)
    fair_app, greedy_app = lab.apply(fair, project, 1.0), lab.apply(greedy, project, 1.6)
    rescore_project(project.pk)
    lab.check(
        project,
        "Abandoned a job 10 days ago vs 700 days ago",
        "recent penalty is larger",
        f"penalty {lab.score(recent_app).penalty:.2f} vs {lab.score(old_app).penalty:.2f}",
        lab.score(recent_app).penalty > lab.score(old_app).penalty,
    )
    lab.check(
        project,
        "Quote at 160% of budget vs fair quote",
        "high quote scores lower on proposal",
        f"proposal {lab.score(greedy_app).proposal:.2f} vs {lab.score(fair_app).proposal:.2f}",
        lab.score(greedy_app).proposal < lab.score(fair_app).proposal,
    )


def rising_and_empty(lab: Lab):
    project = lab.project("Rising talent switched off", rising_talent_enabled=False)
    newcomer = lab.person("newcomer", "Navya", "Newcomer", 4, days_old=20, kyc=True)
    application = lab.apply(newcomer, project)
    empty = lab.project("Nobody applied")
    impossible = lab.project("Nobody qualifies")
    ProjectRequirement.objects.create(
        project=impossible, skill=lab.show.lookups["skills"]["Plumbing"], is_mandatory=True
    )
    unqualified = [
        lab.apply(lab.person(f"unqualified{number}", "Uma", f"No{number}", 5), impossible)
        for number in (1, 2)
    ]
    for item in (project, empty, impossible):
        rescore_project(item.pk)
    lab.check(
        project,
        "Promising newcomer on a project with rising talent off",
        "not labelled rising",
        f"is_rising={lab.score(application).is_rising}",
        not lab.score(application).is_rising,
    )
    lab.check(
        empty,
        "Project with no applicants",
        "empty ranked list",
        f"{ApplicationScore.objects.filter(project=empty).count()} scores",
        not ApplicationScore.objects.filter(project=empty).exists(),
    )
    reasons = {lab.score(item).ineligible_reason for item in unqualified}
    lab.check(
        impossible,
        "Mandatory skill nobody has",
        "everyone in 'Not eligible' with the reason",
        ", ".join(sorted(reasons)),
        reasons == {"Missing a mandatory skill"},
    )


SCENARIOS = [
    distance_rules,
    work_modes,
    changed_after_applying,
    ties_and_reviews,
    penalties_and_quotes,
    rising_and_empty,
]


def run_lab() -> list:
    lab = Lab()
    for scenario in SCENARIOS:
        scenario(lab)
    return lab.checks
