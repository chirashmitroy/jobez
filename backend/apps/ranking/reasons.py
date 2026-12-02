from apps.ranking.components import bayesian_rating

MAX_REASONS = 5
VERIFIED_LEVELS = ("ASSESSED", "CONFIRMED", "PLATFORM")


def skills_reason(project, applicant):
    total = len(project.requirements)
    if total == 0:
        return None
    matched = sum(1 for requirement in project.requirements if requirement.skill_id in applicant.skills)
    return f"{matched}/{total} required skills"


def verified_skills_reason(applicant):
    count = sum(1 for claim in applicant.skills.values() if claim.level in VERIFIED_LEVELS)
    return f"{count} verified skills" if count else None


def track_record_reason(applicant, params):
    if applicant.completed >= 1:
        return f"{bayesian_rating(applicant, params):.1f}★ from {applicant.completed} projects"
    return "New to the platform"


def badge_reason(applicant):
    kinds = {kind for kind, badge in applicant.badges if badge != "NONE"}
    badges = {badge for _, badge in applicant.badges}
    if "DEGREE" in kinds:
        return "Degree verified"
    if "FMC_VERIFIED" in badges:
        return "Verified by FMC"
    if "DIGILOCKER" in badges:
        return "DigiLocker verified"
    return None


def quote_far_below(project, proposal):
    if not proposal.quoted_amount or not project.budget:
        return False
    return proposal.quoted_amount / project.budget < 0.5


def build_reasons(result, project, applicant, proposal, params):
    candidates = [
        skills_reason(project, applicant),
        verified_skills_reason(applicant),
        f"{result.distance_km:.1f} km away" if result.distance_km is not None else None,
        track_record_reason(applicant, params),
        badge_reason(applicant),
        "Rising talent" if result.is_rising else None,
        "Quote far below budget" if quote_far_below(project, proposal) else None,
        "Currently busy" if result.dampener > 0 else None,
    ]
    return [reason for reason in candidates if reason][:MAX_REASONS]
