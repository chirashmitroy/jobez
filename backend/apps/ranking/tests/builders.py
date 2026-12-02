from apps.ranking.defaults import DEFAULT_PARAMS, DEFAULT_WEIGHTS
from apps.ranking.facts import ApplicantFacts, Area, ProjectFacts, ProposalFacts, Requirement, SkillClaim

CARPENTRY, INTERIOR, AUTOCAD = 1, 2, 3
SATELLITE = (23.0300, 72.5170)
CONFIG = {"weights": dict(DEFAULT_WEIGHTS), "params": dict(DEFAULT_PARAMS), "version": 1}


def project_facts(**overrides):
    values = {
        "id": 1,
        "type_id": 10,
        "industry_id": 20,
        "work_mode": "ONSITE",
        "latitude": SATELLITE[0],
        "longitude": SATELLITE[1],
        "distance_rule": "FLEXIBLE",
        "max_distance_km": 25.0,
        "budget": 250000.0,
        "days_left": 45,
        "requirements": [
            Requirement(CARPENTRY, True, 3.0),
            Requirement(INTERIOR, False, 2.0),
            Requirement(AUTOCAD, False, None),
        ],
    }
    values.update(overrides)
    return ProjectFacts(**values)


def applicant_facts(**overrides):
    values = {
        "id": 100,
        "standing": "NORMAL",
        "work_mode": "BOTH",
        "phone_verified": True,
        "kyc_verified": False,
        "skills": {CARPENTRY: SkillClaim(5.0, "SELF")},
        "areas": [Area(SATELLITE[0], SATELLITE[1], 10.0)],
        "credential_levels": [],
        "weighted_rating_sum": 0.0,
        "weighted_rating_count": 0.0,
        "completed": 0,
        "abandoned": 0,
        "timed": 0,
        "on_time": 0,
    }
    values.update(overrides)
    return ApplicantFacts(**values)


def proposal_facts(quoted_amount=240000.0, timeline_days=30):
    return ProposalFacts(quoted_amount, timeline_days)
