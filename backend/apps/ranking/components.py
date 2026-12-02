import math

from apps.core.geo import haversine_km

LEVEL_WEIGHTS = {"SELF": 0.3, "DOCUMENT": 0.5, "ASSESSED": 0.7, "CONFIRMED": 0.8, "PLATFORM": 1.0}
BAD_OUTCOME_PARAMS = {
    "ABANDONED": "penalty_abandoned",
    "CANCELLED_AFTER_ACCEPT": "penalty_cancelled_after_accept",
    "LOST_DISPUTE": "penalty_lost_dispute",
    "FRAUD_CLAIM": "penalty_fraud_claim",
}


def nearest_area(project, applicant) -> tuple[float | None, bool]:
    best_distance = None
    inside_any = False
    for area in applicant.areas:
        distance = haversine_km(project.latitude, project.longitude, area.latitude, area.longitude)
        if distance <= area.radius_km:
            inside_any = True
        if best_distance is None or distance < best_distance:
            best_distance = distance
    return best_distance, inside_any


def check_eligibility(project, applicant) -> tuple[bool, str, float | None]:
    if applicant.standing != "NORMAL":
        return False, "Account is restricted", None
    for requirement in project.requirements:
        if requirement.is_mandatory and requirement.skill_id not in applicant.skills:
            return False, "Missing a mandatory skill", None
    if project.work_mode == "ONSITE" and applicant.work_mode == "REMOTE":
        return False, "Works remotely only", None
    if project.work_mode == "REMOTE" and applicant.work_mode == "ONSITE":
        return False, "Works on-site only", None
    if project.work_mode == "REMOTE":
        return True, "", None
    distance, inside = nearest_area(project, applicant)
    if project.work_mode == "HYBRID":
        return True, "", distance
    if distance is None:
        return False, "No work area set", None
    if project.distance_rule == "STRICT" and not inside:
        return False, "Outside their own work area", distance
    if project.distance_rule == "FLEXIBLE" and distance > project.max_distance_km:
        return False, "Beyond the project's maximum distance", distance
    return True, "", distance


def skill_score(project, applicant) -> float:
    total = 0.0
    earned = 0.0
    for requirement in project.requirements:
        weight = 2.0 if requirement.is_mandatory else 1.0
        total += weight
        claim = applicant.skills.get(requirement.skill_id)
        if claim is None:
            continue
        experience = 1.0
        if requirement.min_years:
            experience = min(1.0, claim.years / requirement.min_years)
        earned += weight * LEVEL_WEIGHTS[claim.level] * experience
    if total == 0:
        return 0.5
    return earned / total


def domain_score(project, applicant) -> float:
    score = 0.0
    if applicant.industry_counts.get(project.industry_id, 0) > 0:
        score += 0.5
    if applicant.type_counts.get(project.type_id, 0) > 0:
        score += 0.5
    return score


def fit_score(skill: float, domain: float) -> float:
    return 0.8 * skill + 0.2 * domain


def bayesian_rating(applicant, params: dict) -> float:
    prior = params["prior_strength"]
    mean = params["platform_mean_rating"]
    return (prior * mean + applicant.weighted_rating_sum) / (prior + applicant.weighted_rating_count)


def reputation_score(applicant, params: dict) -> float:
    rating_part = (bayesian_rating(applicant, params) - 1) / 4
    completion = (applicant.completed + 4) / (applicant.completed + applicant.abandoned + 5)
    on_time = (applicant.on_time + 4) / (applicant.timed + 5)
    return 0.6 * rating_part + 0.25 * completion + 0.15 * on_time


def proximity_score(distance_km: float | None, params: dict) -> float:
    if distance_km is None:
        return 0.0
    return math.exp(-distance_km / params["distance_scale_km"])


def verification_score(applicant) -> float:
    credential_points = sum(LEVEL_WEIGHTS[level] for level in applicant.credential_levels if level != "SELF")
    credentials = min(1.0, credential_points / 3)
    phone = 0.2 if applicant.phone_verified else 0.0
    kyc = 0.3 if applicant.kyc_verified else 0.0
    return phone + kyc + 0.5 * credentials


def price_score(quote: float | None, budget: float | None) -> float:
    if not quote or not budget:
        return 0.5
    ratio = quote / budget
    if ratio < 0.5:
        return 0.2
    if ratio < 0.8:
        return 0.7
    if ratio <= 1.1:
        return 1.0
    if ratio <= 1.3:
        return 0.6
    return 0.3


def timeline_score(timeline_days: int | None, days_left: int | None) -> float:
    if not timeline_days or days_left is None:
        return 0.5
    if days_left <= 0:
        return 0.0
    if timeline_days <= days_left:
        return 1.0
    return max(0.0, 1 - (timeline_days - days_left) / days_left)


def proposal_score(proposal, project) -> float:
    price = price_score(proposal.quoted_amount, project.budget)
    timeline = timeline_score(proposal.timeline_days, project.days_left)
    return 0.7 * price + 0.3 * timeline


def responsiveness_score(avg_reply_minutes: float | None) -> float:
    if avg_reply_minutes is None:
        return 0.6
    return math.exp(-avg_reply_minutes / 720)


def reviewer_credibility(
    phone_verified: bool, kyc_verified: bool, completed: int, account_age_days: int, ring_flagged: bool
) -> float:
    score = 0.2
    if phone_verified:
        score += 0.2
    if kyc_verified:
        score += 0.2
    score += 0.2 * min(1.0, completed / 5)
    if account_age_days >= 90:
        score += 0.2
    if ring_flagged:
        score *= 0.1
    return score


def decay(age_days: float, half_life_days: float) -> float:
    return 0.5 ** (age_days / half_life_days)


def penalty_points(strikes, bad_outcomes, now, params: dict) -> float:
    total = 0.0
    for strike in strikes:
        base = params["penalty_warning"] if strike.level == "WARNING" else params["penalty_restriction"]
        total += base * decay((now - strike.created_at).days, params["penalty_half_life_days"])
    for outcome in bad_outcomes:
        base = params[BAD_OUTCOME_PARAMS[outcome.kind]]
        total += base * decay((now - outcome.at).days, params["penalty_half_life_days"])
    return min(total, params["penalty_cap"])


def exploration_bonus(skill: float, applicant, params: dict) -> float:
    if skill < params["rising_min_skill"] or applicant.penalty_points > 0:
        return 0.0
    return params["exploration_points"] / math.sqrt(1 + applicant.completed)


def busy_dampener(applicant, params: dict) -> float:
    each = params["busy_points_each"]
    extra_active = max(0, applicant.active_engagements - params["busy_active_threshold"] + 1)
    extra_wins = max(0, applicant.recent_wins_7d - params["busy_wins_threshold"] + 1)
    return min(params["busy_cap"], each * (extra_active + extra_wins))
