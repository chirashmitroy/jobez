import math
from dataclasses import dataclass
from datetime import datetime, timedelta

import pytest

from apps.ranking.components import (
    bayesian_rating,
    busy_dampener,
    check_eligibility,
    decay,
    domain_score,
    exploration_bonus,
    penalty_points,
    price_score,
    proximity_score,
    reputation_score,
    responsiveness_score,
    reviewer_credibility,
    skill_score,
    timeline_score,
    verification_score,
)
from apps.ranking.facts import Area, Requirement, SkillClaim
from apps.ranking.tests.builders import AUTOCAD, CARPENTRY, CONFIG, INTERIOR, applicant_facts, project_facts

PARAMS = CONFIG["params"]


def test_newcomer_reputation_is_neutral():
    assert reputation_score(applicant_facts(), PARAMS) == pytest.approx(0.77)


def test_bayesian_shrinkage_one_versus_thirty_reviews():
    one = applicant_facts(weighted_rating_sum=5.0, weighted_rating_count=1.0)
    thirty = applicant_facts(weighted_rating_sum=150.0, weighted_rating_count=30.0)

    assert bayesian_rating(one, PARAMS) == pytest.approx(25 / 6)
    assert bayesian_rating(thirty, PARAMS) == pytest.approx(170 / 35)


def test_many_low_ratings_go_below_neutral():
    poor = applicant_facts(weighted_rating_sum=40.0, weighted_rating_count=20.0, completed=20, abandoned=3)

    assert reputation_score(poor, PARAMS) < 0.6


@pytest.mark.parametrize(
    ("phone", "kyc", "completed", "age", "ring", "expected"),
    [
        (False, False, 0, 0, False, 0.2),
        (True, True, 5, 200, False, 1.0),
        (True, False, 2, 30, False, 0.48),
        (True, True, 5, 200, True, 0.1),
    ],
)
def test_reviewer_credibility(phone, kyc, completed, age, ring, expected):
    assert reviewer_credibility(phone, kyc, completed, age, ring) == pytest.approx(expected)


def test_ring_flagged_reviewer_counts_at_ten_percent():
    honest = reviewer_credibility(True, False, 0, 10, False)

    assert reviewer_credibility(True, False, 0, 10, True) == pytest.approx(honest * 0.1)


@pytest.mark.parametrize(
    ("project_overrides", "applicant_overrides", "eligible", "reason"),
    [
        ({}, {"standing": "RESTRICTED"}, False, "Account is restricted"),
        ({}, {"skills": {AUTOCAD: SkillClaim(2, "SELF")}}, False, "Missing a mandatory skill"),
        ({}, {"work_mode": "REMOTE"}, False, "Works remotely only"),
        ({"work_mode": "REMOTE"}, {"work_mode": "ONSITE"}, False, "Works on-site only"),
        ({}, {"areas": []}, False, "No work area set"),
        (
            {"distance_rule": "STRICT"},
            {"areas": [Area(23.0365, 72.5611, 2.0)]},
            False,
            "Outside their own work area",
        ),
        ({}, {"areas": [Area(22.3072, 73.1812, 15.0)]}, False, "Beyond the project's maximum distance"),
        ({}, {}, True, ""),
        ({"work_mode": "REMOTE"}, {"areas": []}, True, ""),
        ({"work_mode": "HYBRID"}, {"areas": []}, True, ""),
    ],
)
def test_eligibility_gates(project_overrides, applicant_overrides, eligible, reason):
    result = check_eligibility(project_facts(**project_overrides), applicant_facts(**applicant_overrides))

    assert result[:2] == (eligible, reason)


def test_flexible_allows_outside_own_radius_within_max():
    wasim = applicant_facts(areas=[Area(23.1950, 72.5170, 10.0)])

    assert check_eligibility(project_facts(), wasim)[0] is True
    assert check_eligibility(project_facts(distance_rule="STRICT"), wasim)[0] is False


def test_skill_score_weights_mandatory_level_and_experience():
    applicant = applicant_facts(
        skills={
            CARPENTRY: SkillClaim(1.5, "PLATFORM"),
            INTERIOR: SkillClaim(4.0, "ASSESSED"),
            AUTOCAD: SkillClaim(1.0, "SELF"),
        }
    )

    expected = (2 * 1.0 * 0.5 + 1 * 0.7 * 1.0 + 1 * 0.3 * 1.0) / 4

    assert skill_score(project_facts(), applicant) == pytest.approx(expected)


def test_skill_score_without_requirements_is_half():
    assert skill_score(project_facts(requirements=[]), applicant_facts()) == 0.5


def test_domain_score():
    applicant = applicant_facts(industry_counts={20: 2}, type_counts={10: 1})

    assert domain_score(project_facts(), applicant) == 1.0
    assert domain_score(project_facts(industry_id=99), applicant) == 0.5


@pytest.mark.parametrize(
    ("quote", "budget", "expected"),
    [
        (None, 100, 0.5),
        (49, 100, 0.2),
        (50, 100, 0.7),
        (79, 100, 0.7),
        (80, 100, 1.0),
        (110, 100, 1.0),
        (111, 100, 0.6),
        (130, 100, 0.6),
        (131, 100, 0.3),
    ],
)
def test_price_bands(quote, budget, expected):
    assert price_score(quote, budget) == expected


@pytest.mark.parametrize(
    ("timeline", "days_left", "expected"),
    [(None, 10, 0.5), (10, None, 0.5), (5, 0, 0.0), (10, 10, 1.0), (15, 10, 0.5), (30, 10, 0.0)],
)
def test_timeline_edges(timeline, days_left, expected):
    assert timeline_score(timeline, days_left) == expected


def test_proximity_and_responsiveness_curves():
    assert proximity_score(None, PARAMS) == 0.0
    assert proximity_score(5, PARAMS) == pytest.approx(math.exp(-1))
    assert responsiveness_score(None) == 0.6
    assert responsiveness_score(720) == pytest.approx(math.exp(-1))


def test_verification_score():
    applicant = applicant_facts(kyc_verified=True, credential_levels=["CONFIRMED", "SELF", "DOCUMENT"])

    assert verification_score(applicant) == pytest.approx(0.2 + 0.3 + 0.5 * (1.3 / 3))


def test_exploration_bonus_decreases_with_completed_work():
    bonuses = [exploration_bonus(0.8, applicant_facts(completed=count), PARAMS) for count in (0, 1, 3, 8)]

    assert bonuses == pytest.approx([8, 8 / math.sqrt(2), 4, 8 / 3])
    assert exploration_bonus(0.4, applicant_facts(), PARAMS) == 0
    assert exploration_bonus(0.8, applicant_facts(penalty_points=1), PARAMS) == 0


@pytest.mark.parametrize(("active", "wins", "expected"), [(2, 2, 0), (3, 2, 2), (5, 4, 10), (9, 9, 10)])
def test_busy_dampener_and_cap(active, wins, expected):
    assert busy_dampener(applicant_facts(active_engagements=active, recent_wins_7d=wins), PARAMS) == expected


@dataclass
class FakeStrike:
    level: str
    created_at: datetime


@dataclass
class FakeOutcome:
    kind: str
    at: datetime


@pytest.mark.parametrize(("age_days", "expected"), [(0, 15), (180, 7.5), (360, 3.75)])
def test_penalty_decay(age_days, expected):
    now = datetime(2026, 10, 1)
    strikes = [FakeStrike("RESTRICTION", now - timedelta(days=age_days))]

    assert penalty_points(strikes, [], now, PARAMS) == pytest.approx(expected)


def test_penalty_outcomes_and_cap():
    now = datetime(2026, 10, 1)
    outcomes = [FakeOutcome("ABANDONED", now)] * 3 + [FakeOutcome("CANCELLED_AFTER_ACCEPT", now)]

    assert penalty_points([], outcomes, now, PARAMS) == 38
    assert penalty_points([], [FakeOutcome("FRAUD_CLAIM", now)] * 2, now, PARAMS) == 60


def test_decay_half_life():
    assert decay(365, 365) == 0.5


def test_requirement_dataclass():
    assert Requirement(1, True, None).min_years is None
