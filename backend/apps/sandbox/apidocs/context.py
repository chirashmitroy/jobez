from dataclasses import dataclass

from apps.billing.models import Plan
from apps.cases.models import Case
from apps.chat.models import Conversation
from apps.interactions.models import Application
from apps.market.models import Industry, Project, ProjectType, Skill
from apps.sandbox.demo.people import demo_email
from apps.users.models import Account, Locality, Profile

NEW_USER_EMAIL = "asha.newuser@demo.fmc.local"


@dataclass
class DocsContext:
    omkar: Profile
    varun: Profile
    showroom: Project
    dashboard: Project
    skills: dict
    project_type: ProjectType
    industry: Industry
    locality: Locality
    standard_monthly: Plan
    insured_plus_yearly: Plan
    kavita_claim: Case
    kavita_scam: Case
    dispute: Case
    varun_application: Application
    dashboard_conversation: Conversation | None


def profile(key: str) -> Profile:
    return Profile.objects.select_related("account").get(account__email=demo_email(key))


def build_context() -> DocsContext:
    showroom = Project.objects.get(title="Showroom interior fit-out")
    varun = profile("varun")
    return DocsContext(
        omkar=profile("omkar"),
        varun=varun,
        showroom=showroom,
        dashboard=Project.objects.get(title="Inventory dashboard web app"),
        skills={skill.name: skill for skill in Skill.objects.all()},
        project_type=ProjectType.objects.get(name="Interior Fit-out"),
        industry=Industry.objects.get(name="Retail"),
        locality=Locality.objects.get(name="Navrangpura"),
        standard_monthly=Plan.objects.get(tier="STANDARD", duration_months=1),
        insured_plus_yearly=Plan.objects.get(tier="INSURED_PLUS", duration_months=12),
        kavita_claim=Case.objects.get(kind="CLAIM", complainant__account__email=demo_email("kavita")),
        kavita_scam=Case.objects.get(kind="SCAM", complainant__account__email=demo_email("kavita")),
        dispute=Case.objects.get(kind="DISPUTE", complainant__account__email=demo_email("neha")),
        varun_application=Application.objects.get(project=showroom, applicant=varun),
        dashboard_conversation=Conversation.objects.filter(
            application__project__title="Inventory dashboard web app"
        )
        .order_by("pk")
        .first(),
    )


def create_new_user() -> Account:
    return Account.objects.create_user(email=NEW_USER_EMAIL)
