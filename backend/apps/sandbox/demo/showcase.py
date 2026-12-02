from datetime import timedelta

from django.utils import timezone
from faker import Faker

from apps.core.exceptions import RuleBroken
from apps.interactions.services import apply_to_project
from apps.market.models import Project, ProjectRequirement
from apps.sandbox.demo.history import ClientPool, far_point, make_history
from apps.sandbox.demo.people import add_area, add_skills, make_person

FIT_OUT_SKILLS = ("Carpentry", "Interior Design", "AutoCAD")
WEB_SKILLS = ("Python", "Django", "React")


class Showcase:
    def __init__(self, lookups, rng, prefix=""):
        self.lookups = lookups
        self.rng = rng
        self.pool = ClientPool(lookups, rng, prefix)
        self.faker = Faker("en_IN")
        self.faker.seed_instance(42)
        self.people = {}
        self.results = {}

    def skills(self, names):
        return [self.lookups["skills"][name] for name in names]

    def fit_out_history(self, person, ratings, quality="credible", abandoned=0, on_time_rate=0.85):
        skills = self.skills(FIT_OUT_SKILLS)
        make_history(self.pool, person, ratings, quality, skills, abandoned, on_time_rate=on_time_rate)

    def build_owner(self):
        self.people["omkar"] = make_person("omkar", "Omkar", "Shah", days_old=400, kyc=True)

    def build_project_a(self):
        lookups = self.lookups
        project = Project.objects.create(
            owner=self.people["omkar"],
            title="Showroom interior fit-out",
            description="Fit out a 2,000 sq ft retail showroom in Satellite with custom carpentry.",
            project_type=lookups["types"]["Interior Fit-out"],
            industry=lookups["industries"]["Retail"],
            deadline=timezone.localdate() + timedelta(days=45),
            work_mode=Project.WorkMode.ONSITE,
            location_name="Satellite, Ahmedabad",
            latitude="23.030000",
            longitude="72.517000",
            distance_rule=Project.DistanceRule.FLEXIBLE,
            max_distance_km=25,
            payment_amount=250000,
            payment_terms="30% on start, 70% on completion.",
        )
        skills = lookups["skills"]
        ProjectRequirement.objects.create(
            project=project, skill=skills["Carpentry"], is_mandatory=True, min_years=3
        )
        ProjectRequirement.objects.create(project=project, skill=skills["Interior Design"], min_years=2)
        ProjectRequirement.objects.create(project=project, skill=skills["AutoCAD"])
        return project

    def build_project_b(self):
        lookups = self.lookups
        project = Project.objects.create(
            owner=self.people["omkar"],
            title="Inventory dashboard web app",
            description="Build a stock and sales dashboard for our showroom chain.",
            project_type=lookups["types"]["Web Development"],
            industry=lookups["industries"]["Retail"],
            deadline=timezone.localdate() + timedelta(days=60),
            work_mode=Project.WorkMode.REMOTE,
            payment_amount=120000,
        )
        skills = lookups["skills"]
        ProjectRequirement.objects.create(project=project, skill=skills["Python"], is_mandatory=True)
        ProjectRequirement.objects.create(project=project, skill=skills["Django"], is_mandatory=True)
        ProjectRequirement.objects.create(project=project, skill=skills["React"])
        return project

    def worker(self, key, first, last, km, bearing, radius, years, **person):
        profile = make_person(key, first, last, **person)
        if km is not None:
            add_area(profile, "Work area", far_point(km, bearing), radius)
        add_skills(profile, self.lookups["skills"], years)
        self.people[key] = profile
        return profile

    def apply(self, key, project, quote_ratio=1.0, timeline=30, note=None):
        profile = self.people[key]
        data = {
            "cover_note": note
            or f"{profile.first_name} here. I have relevant experience and can start this week.",
            "quoted_amount": round(float(project.payment_amount) * quote_ratio, 2),
            "timeline_days": timeline,
        }
        try:
            return apply_to_project(profile, project, data)
        except RuleBroken as error:
            self.results[key] = error.message
            return None
