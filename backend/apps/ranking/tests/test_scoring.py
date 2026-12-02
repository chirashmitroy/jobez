import pytest

from apps.ranking.facts import SkillClaim
from apps.ranking.reasons import build_reasons
from apps.ranking.scoring import effective_weights, score
from apps.ranking.tests.builders import (
    AUTOCAD,
    CARPENTRY,
    CONFIG,
    applicant_facts,
    project_facts,
    proposal_facts,
)


def test_remote_moves_proximity_weight_into_fit():
    weights = effective_weights(CONFIG["weights"], "REMOTE")

    assert weights["fit"] == pytest.approx(0.5)
    assert weights["proximity"] == 0


def test_hybrid_halves_proximity():
    weights = effective_weights(CONFIG["weights"], "HYBRID")

    assert weights["fit"] == pytest.approx(0.425)
    assert weights["proximity"] == pytest.approx(0.075)


def test_onsite_keeps_weights():
    assert effective_weights(CONFIG["weights"], "ONSITE") == CONFIG["weights"]


def test_score_combines_components_exactly():
    result = score(project_facts(), applicant_facts(), proposal_facts(), CONFIG)
    weights = CONFIG["weights"]
    base = 100 * sum(
        weights[name] * getattr(result, name)
        for name in ("fit", "reputation", "proximity", "verification", "proposal", "responsiveness")
    )

    assert result.eligible
    assert result.distance_km == pytest.approx(0, abs=1e-6)
    assert result.final_score == round(base + result.bonus - result.penalty - result.dampener, 2)


def test_newcomer_with_good_skills_is_rising():
    rising = applicant_facts(
        skills={CARPENTRY: SkillClaim(5, "PLATFORM"), AUTOCAD: SkillClaim(2, "ASSESSED")}
    )

    result = score(project_facts(), rising, proposal_facts(), CONFIG)

    assert result.is_rising
    assert result.bonus == 8


def test_penalised_or_experienced_is_not_rising():
    claims = {CARPENTRY: SkillClaim(5, "PLATFORM")}

    penalised = score(
        project_facts(), applicant_facts(skills=claims, penalty_points=3), proposal_facts(), CONFIG
    )
    experienced = score(
        project_facts(), applicant_facts(skills=claims, completed=3), proposal_facts(), CONFIG
    )

    assert not penalised.is_rising
    assert not experienced.is_rising


def test_final_score_is_clamped():
    result = score(
        project_facts(), applicant_facts(penalty_points=60, active_engagements=20), proposal_facts(), CONFIG
    )

    assert result.final_score >= 0


def test_ineligible_still_scored():
    result = score(project_facts(), applicant_facts(work_mode="REMOTE"), proposal_facts(), CONFIG)

    assert not result.eligible
    assert result.fit > 0


def test_reasons_order_and_limit():
    applicant = applicant_facts(
        skills={CARPENTRY: SkillClaim(5, "PLATFORM")},
        weighted_rating_sum=45.0,
        weighted_rating_count=10.0,
        completed=10,
        active_engagements=5,
        badges=[("CERTIFICATE", "FMC_VERIFIED")],
    )
    result = score(project_facts(), applicant, proposal_facts(quoted_amount=100000), CONFIG)

    reasons = build_reasons(
        result, project_facts(), applicant, proposal_facts(quoted_amount=100000), CONFIG["params"]
    )

    assert reasons == [
        "1/3 required skills",
        "1 verified skills",
        "0.0 km away",
        "4.3★ from 10 projects",
        "Verified by FMC",
    ]


def test_reasons_for_newcomer():
    applicant = applicant_facts(badges=[("DEGREE", "DIGILOCKER")])
    project = project_facts(work_mode="REMOTE")
    result = score(project, applicant, proposal_facts(), CONFIG)

    reasons = build_reasons(result, project, applicant, proposal_facts(), CONFIG["params"])

    assert reasons == ["1/3 required skills", "New to the platform", "Degree verified"]
