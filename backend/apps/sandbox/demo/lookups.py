from decimal import Decimal

from django.utils.text import slugify

from apps.billing.models import Plan
from apps.market.models import Industry, ProjectType, Skill
from apps.ranking.defaults import DEFAULT_PARAMS, DEFAULT_WEIGHTS
from apps.ranking.models import RankingConfig
from apps.trust.defaults import ensure_default_rules
from apps.trust.models import RiskRule
from apps.users.models import Locality

PROJECT_TYPES = [
    "Interior Fit-out",
    "Web Development",
    "Mobile App",
    "Electrical Work",
    "Graphic Design",
    "Event Management",
]
INDUSTRIES = ["Retail", "Manufacturing", "Hospitality", "Education", "Healthcare", "Real Estate"]
SKILLS = [
    ("Carpentry", "Construction", True),
    ("Interior Design", "Design", True),
    ("AutoCAD", "Design", True),
    ("Electrical Wiring", "Construction", True),
    ("Plumbing", "Construction", True),
    ("Painting", "Construction", False),
    ("Masonry", "Construction", False),
    ("False Ceiling", "Construction", True),
    ("Modular Furniture", "Construction", True),
    ("Site Supervision", "Construction", False),
    ("Python", "Software", True),
    ("Django", "Software", True),
    ("React", "Software", True),
    ("Flutter", "Software", True),
    ("PostgreSQL", "Software", True),
    ("Node.js", "Software", True),
    ("Android", "Software", True),
    ("iOS", "Software", True),
    ("Figma", "Design", True),
    ("Photoshop", "Design", True),
    ("Illustrator", "Design", True),
    ("Brand Identity", "Design", False),
    ("Event Planning", "Events", False),
    ("Stage Management", "Events", False),
    ("Catering Coordination", "Events", False),
    ("Sales", "Business", False),
    ("Digital Marketing", "Business", False),
    ("Copywriting", "Business", False),
    ("Accounting", "Business", False),
    ("Photography", "Media", False),
]
PLAN_PRICES = {
    "STANDARD": ("Standard", ["499.00", "2499.00", "4499.00"]),
    "INSURED": ("Protected", ["899.00", "4499.00", "7999.00"]),
    "INSURED_PLUS": ("Protected+", ["1499.00", "7499.00", "13499.00"]),
}
QUOTAS = {1: 1, 6: 3, 12: 6}
LOCALITIES = [
    ("Navrangpura", "Ahmedabad", "23.036500", "72.561100"),
    ("Satellite", "Ahmedabad", "23.030000", "72.517000"),
    ("Vastrapur", "Ahmedabad", "23.039500", "72.529000"),
    ("Bopal", "Ahmedabad", "23.033000", "72.470000"),
    ("Maninagar", "Ahmedabad", "22.996200", "72.603000"),
    ("Chandkheda", "Ahmedabad", "23.110000", "72.584000"),
    ("Naroda", "Ahmedabad", "23.070000", "72.660000"),
    ("Vatva", "Ahmedabad", "22.966000", "72.630000"),
    ("Gandhinagar", "Gandhinagar", "23.215600", "72.636900"),
    ("Surat", "Surat", "21.170200", "72.831100"),
    ("Vadodara", "Vadodara", "22.307200", "73.181200"),
]


def named(model, name):
    item, _ = model.objects.get_or_create(slug=slugify(name), defaults={"name": name})
    return item


def seed_plans():
    for tier, (display_name, prices) in PLAN_PRICES.items():
        for months, price in zip((1, 6, 12), prices, strict=True):
            quota = QUOTAS[months] if tier == "INSURED_PLUS" else 0
            Plan.objects.update_or_create(
                tier=tier,
                duration_months=months,
                defaults={
                    "display_name": display_name,
                    "price": Decimal(price),
                    "verification_quota": quota,
                    "assessment_quota": quota,
                },
            )


WORKEZ_PLANS = {
    "WORKEZ_SOLO": ("Work-Ez Solo", "999.00", 1, 1, 5, False),
    "WORKEZ_TEAM": ("Work-Ez Team", "2999.00", 5, 3, 25, True),
    "WORKEZ_BUSINESS": ("Work-Ez Business", "7999.00", 15, 10, 100, True),
}
WORKEZ_YEARLY_MONTHS_CHARGED = 10


def seed_workez_plans():
    for tier, (display_name, monthly, seats, spaces, storage, staging) in WORKEZ_PLANS.items():
        for months, charged in ((1, 1), (12, WORKEZ_YEARLY_MONTHS_CHARGED)):
            Plan.objects.update_or_create(
                tier=tier,
                duration_months=months,
                defaults={
                    "product": "WORKEZ",
                    "display_name": display_name,
                    "price": Decimal(monthly) * charged,
                    "seats_included": seats,
                    "spaces_included": spaces,
                    "storage_gb": storage,
                    "staging_enabled": staging,
                },
            )


def seed_lookups() -> dict:
    project_types = {name: named(ProjectType, name) for name in PROJECT_TYPES}
    industries = {name: named(Industry, name) for name in INDUSTRIES}
    skills = {}
    for name, category, technical in SKILLS:
        skills[name], _ = Skill.objects.get_or_create(
            slug=slugify(name), defaults={"name": name, "category": category, "is_technical": technical}
        )
    for name, city, lat, lng in LOCALITIES:
        Locality.objects.get_or_create(city=city, name=name, defaults={"latitude": lat, "longitude": lng})
    seed_plans()
    seed_workez_plans()
    if not RankingConfig.objects.filter(project_type__isnull=True, is_active=True).exists():
        RankingConfig.objects.create(version=1, weights=DEFAULT_WEIGHTS, params=DEFAULT_PARAMS)
    ensure_default_rules(RiskRule)
    return {"types": project_types, "industries": industries, "skills": skills}
