from dataclasses import dataclass, replace

from django.utils.text import slugify

from apps.interactions.models import Application
from apps.market.models import Project
from apps.ranking.components import bayesian_rating
from apps.ranking.config import load_config
from apps.ranking.facts import build_applicant_facts, build_project_facts, build_proposal_facts
from apps.ranking.reasons import build_reasons
from apps.ranking.scoring import score
from apps.ranking.selectors import ranked_page

PAGE_SIZE = 20
HEADER = "rank  name       final  fit   rep   prox  verif prop  resp  +bonus -pen  -busy  flags"


@dataclass
class Row:
    application_id: int
    name: str
    eligible: bool
    reason: str
    final_score: float
    is_rising: bool
    parts: dict
    reasons: list


def find_project(slug: str) -> Project | None:
    first_word = slug.split("-")[0]
    for project in Project.objects.filter(title__icontains=first_word).order_by("id"):
        if slugify(project.title) == slug:
            return project
    return None


def open_applications(project: Project):
    return Application.objects.filter(
        project=project, status__in=["PENDING", "SHORTLISTED"], is_hidden=False
    ).select_related("applicant")


def stored_rows(project: Project, page: int, rising: bool) -> list:
    share = load_config(project.project_type_id)["params"]["rising_share"]
    view = replace_project(project, rising)
    items = ranked_page(view, page, PAGE_SIZE, share)
    return [row_from_score(item) for item in items]


def replace_project(project: Project, rising: bool) -> Project:
    project.rising_talent_enabled = rising and project.rising_talent_enabled
    return project


def row_from_score(item) -> Row:
    parts = {
        name: getattr(item, name)
        for name in ("fit", "reputation", "proximity", "verification", "proposal", "responsiveness")
    }
    parts.update({"bonus": item.bonus, "penalty": item.penalty, "dampener": item.dampener})
    return Row(
        item.application_id,
        item.application.applicant.first_name,
        item.eligible,
        item.ineligible_reason,
        item.final_score,
        item.is_rising,
        parts,
        item.reasons,
    )


def memory_rows(project: Project, strict: bool) -> list:
    cfg = load_config(project.project_type_id)
    project_facts = build_project_facts(project)
    if strict:
        project_facts = replace(project_facts, distance_rule="STRICT")
    rows = []
    for application in open_applications(project):
        applicant = build_applicant_facts(application.applicant_id)
        proposal = build_proposal_facts(application)
        result = score(project_facts, applicant, proposal, cfg)
        parts = {
            name: getattr(result, name)
            for name in ("fit", "reputation", "proximity", "verification", "proposal", "responsiveness")
        }
        parts.update({"bonus": result.bonus, "penalty": result.penalty, "dampener": result.dampener})
        reasons = build_reasons(result, project_facts, applicant, proposal, cfg["params"])
        rows.append(
            Row(
                application.pk,
                application.applicant.first_name,
                result.eligible,
                result.ineligible_reason,
                result.final_score,
                result.is_rising,
                parts,
                reasons,
            )
        )
    return rows


def merge_page(rows: list, page: int, rising: bool, share: float) -> list:
    ordered = sorted(
        (row for row in rows if row.eligible), key=lambda row: (-row.final_score, row.application_id)
    )
    start = (page - 1) * PAGE_SIZE
    if not rising:
        return ordered[start : start + PAGE_SIZE]
    rising_rows = [row for row in ordered if row.is_rising]
    normal_rows = [row for row in ordered if not row.is_rising]
    per_page = round(PAGE_SIZE * share)
    rising_before = min(len(rising_rows), (page - 1) * per_page)
    chosen = rising_rows[rising_before : rising_before + per_page]
    normal_before = start - rising_before
    chosen += normal_rows[normal_before : normal_before + PAGE_SIZE - len(chosen)]
    return sorted(chosen, key=lambda row: (-row.final_score, row.application_id))


def format_row(rank, row: Row) -> str:
    p = row.parts
    flags = "rising" if row.is_rising else ""
    return (
        f"{rank:<5} {row.name:<10} {row.final_score:<6.1f} {p['fit']:<5.2f} {p['reputation']:<5.2f} "
        f"{p['proximity']:<5.2f} {p['verification']:<5.2f} {p['proposal']:<5.2f} {p['responsiveness']:<5.2f} "
        f"{p['bonus']:<6.1f} {p['penalty']:<5.1f} {p['dampener']:<6.1f} {flags}"
    )


def not_eligible_lines(rows: list) -> list:
    lines = ["NOT ELIGIBLE"]
    for row in sorted((row for row in rows if not row.eligible), key=lambda row: -row.final_score):
        lines.append(f"-     {row.name:<10} --     {row.reason}")
    return lines


def explain_lines(project: Project, email: str) -> list:
    application = open_applications(project).filter(applicant__account__email=email.lower()).first()
    if application is None:
        return [f"No open application from {email}."]
    cfg = load_config(project.project_type_id)
    applicant = build_applicant_facts(application.applicant_id)
    project_facts = build_project_facts(project)
    proposal = build_proposal_facts(application)
    result = score(project_facts, applicant, proposal, cfg)
    skills = ", ".join(
        f"{skill_id}:{claim.level}/{claim.years}y" for skill_id, claim in applicant.skills.items()
    )
    return [
        f"Explain {application.applicant.full_name} on {project.title}",
        f"  skills (id:level/years): {skills}",
        f"  distance_km: {result.distance_km}",
        f"  bayesian rating: {bayesian_rating(applicant, cfg['params']):.2f} "
        f"(prior {cfg['params']['prior_strength']} at {cfg['params']['platform_mean_rating']})",
        f"  completed {applicant.completed}, abandoned {applicant.abandoned}, "
        f"on time {applicant.on_time}/{applicant.timed}",
        f"  penalty points {applicant.penalty_points:.1f}, active {applicant.active_engagements}, "
        f"wins 7d {applicant.recent_wins_7d}",
        f"  components: fit {result.fit:.3f} (skill {result.skill:.3f}), reputation {result.reputation:.3f}, "
        f"proximity {result.proximity:.3f}, verification {result.verification:.3f}, "
        f"proposal {result.proposal:.3f}, responsiveness {result.responsiveness:.3f}",
        f"  bonus {result.bonus:.2f}, penalty {result.penalty:.2f}, dampener {result.dampener:.2f}",
        f"  final {result.final_score} eligible={result.eligible} rising={result.is_rising}",
        f"  reasons: {build_reasons(result, project_facts, applicant, proposal, cfg['params'])}",
    ]
