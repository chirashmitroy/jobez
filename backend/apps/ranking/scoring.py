from dataclasses import dataclass

from apps.ranking.components import (
    busy_dampener,
    check_eligibility,
    domain_score,
    exploration_bonus,
    fit_score,
    proposal_score,
    proximity_score,
    reputation_score,
    responsiveness_score,
    skill_score,
    verification_score,
)


@dataclass
class ScoreResult:
    eligible: bool
    ineligible_reason: str
    distance_km: float | None
    fit: float
    skill: float
    reputation: float
    proximity: float
    verification: float
    proposal: float
    responsiveness: float
    bonus: float
    penalty: float
    dampener: float
    final_score: float
    is_rising: bool


def effective_weights(weights, work_mode):
    result = dict(weights)
    if work_mode == "REMOTE":
        result["fit"] += result["proximity"]
        result["proximity"] = 0.0
    if work_mode == "HYBRID":
        half = result["proximity"] / 2
        result["fit"] += half
        result["proximity"] = half
    return result


def score(project, applicant, proposal, cfg):
    params = cfg["params"]
    eligible, reason, distance = check_eligibility(project, applicant)
    skill = skill_score(project, applicant)
    parts = {
        "fit": fit_score(skill, domain_score(project, applicant)),
        "reputation": reputation_score(applicant, params),
        "proximity": proximity_score(distance, params),
        "verification": verification_score(applicant),
        "proposal": proposal_score(proposal, project),
        "responsiveness": responsiveness_score(applicant.avg_reply_minutes),
    }
    weights = effective_weights(cfg["weights"], project.work_mode)
    base = 100 * sum(weights[name] * parts[name] for name in parts)
    bonus = exploration_bonus(skill, applicant, params)
    dampener = busy_dampener(applicant, params)
    final = max(0.0, min(100.0, base + bonus - applicant.penalty_points - dampener))
    is_rising = (
        eligible
        and applicant.completed <= params["rising_max_completed"]
        and skill >= params["rising_min_skill"]
        and applicant.penalty_points == 0
    )
    return ScoreResult(
        eligible=eligible,
        ineligible_reason=reason,
        distance_km=distance,
        skill=skill,
        bonus=bonus,
        penalty=applicant.penalty_points,
        dampener=dampener,
        final_score=round(final, 2),
        is_rising=is_rising,
        **parts,
    )
