from datetime import timedelta

import pytest
from django.utils import timezone

from apps.interactions.models import Review
from apps.interactions.services import create_review
from apps.interactions.tests.factories import make_application
from apps.market.models import Project
from apps.market.tests.factories import SkillFactory, give_skill, make_project
from apps.ranking.models import ApplicationScore, ProfileStats, RankingEvent
from apps.ranking.services.maintenance import confirm_ring, detect_review_rings, refresh_platform_mean_rating
from apps.ranking.services.scores import score_and_save
from apps.ranking.services.stats import recompute_stats
from apps.trust.models import Flag, TrackRecord
from apps.users.tests.factories import WorkAreaFactory
from conftest import make_member

APPLY = {
    "cover_note": "Experienced carpenter with my own team.",
    "quoted_amount": "240000",
    "timeline_days": 30,
}


@pytest.fixture
def carpentry():
    return SkillFactory(name="Carpentry", slug="carpentry")


@pytest.fixture
def owner():
    return make_member(first_name="Omkar")


@pytest.fixture
def project(owner, carpentry):
    return make_project(owner, requirements=[(carpentry, True, 3)], max_distance_km=25)


def worker_with(carpentry, **fields):
    worker = make_member(**fields)
    give_skill(worker, carpentry, years="5.0")
    WorkAreaFactory(profile=worker, latitude="23.039500", longitude="72.529000", radius_km="15.00")
    return worker


@pytest.mark.django_db
def test_applying_produces_a_score(client_for, project, carpentry, django_capture_on_commit_callbacks):
    worker = worker_with(carpentry)

    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(worker).post(f"/api/projects/{project.pk}/apply/", APPLY, format="json")

    score = ApplicationScore.objects.get(application_id=response.json()["id"])
    assert score.eligible
    assert score.is_open
    assert 0 < score.final_score <= 100
    assert score.reasons[0] == "1/1 required skills"


@pytest.mark.django_db
def test_new_review_rescores_open_applications(owner, project, carpentry, django_capture_on_commit_callbacks):
    worker = worker_with(carpentry)
    application = make_application(project, worker)
    before = score_and_save(application.pk).final_score
    past = make_project(owner, status="COMPLETED")
    make_application(past, worker, status="ACCEPTED", outcome="COMPLETED")

    with django_capture_on_commit_callbacks(execute=True):
        create_review(past, owner, worker, 1, "Poor work")

    after = ApplicationScore.objects.get(application=application).final_score
    assert after < before
    assert ProfileStats.objects.get(profile=worker).review_count == 1


@pytest.mark.django_db
def test_applicants_list_is_owner_only(client_for, project, carpentry):
    applicant = worker_with(carpentry)
    score_and_save(make_application(project, applicant).pk)

    assert client_for(applicant).get(f"/api/projects/{project.pk}/applicants/").status_code == 404


@pytest.mark.django_db
def test_applicants_tabs(client_for, owner, project, carpentry, django_capture_on_commit_callbacks):
    good = make_application(project, worker_with(carpentry))
    remote_only = make_application(project, worker_with(carpentry, work_mode="REMOTE"))
    unscored = make_application(project, worker_with(carpentry))
    score_and_save(good.pk)
    score_and_save(remote_only.pk)
    client = client_for(owner)

    with django_capture_on_commit_callbacks(execute=True):
        ranked = client.get(f"/api/projects/{project.pk}/applicants/").json()["results"]
    not_eligible = client.get(f"/api/projects/{project.pk}/applicants/?tab=not_eligible").json()["results"]
    scoring = client.get(f"/api/projects/{project.pk}/applicants/?tab=scoring").json()["results"]

    assert [item["application_id"] for item in ranked] == [good.pk]
    assert not_eligible[0]["ineligible_reason"] == "Works remotely only"
    assert [item["application_id"] for item in scoring] == [unscored.pk]
    assert scoring[0]["scoring"] is True
    assert RankingEvent.objects.filter(kind="IMPRESSION", position=1).count() == 1


@pytest.mark.django_db
def test_applicants_query_count_is_fixed(
    client_for, owner, project, carpentry, django_assert_max_num_queries
):
    for _ in range(25):
        score_and_save(make_application(project, worker_with(carpentry)).pk)
    client = client_for(owner)
    client.get(f"/api/projects/{project.pk}/applicants/")

    with django_assert_max_num_queries(6):
        response = client.get(f"/api/projects/{project.pk}/applicants/")

    assert len(response.json()["results"]) == 20


def seed_scores(project, count, rising_every):
    for index in range(count):
        application = make_application(project, make_member())
        ApplicationScore.objects.create(
            application=application,
            project=project,
            eligible=True,
            is_open=True,
            is_rising=index % rising_every == 0,
            final_score=90 - index,
            scored_at=timezone.now(),
        )


@pytest.mark.django_db
def test_ranked_page_reserves_rising_slots(owner, project):
    from apps.ranking.selectors import ranked_page

    seed_scores(project, 60, rising_every=10)

    page = ranked_page(project, 1, 20, 0.2)
    plain = ranked_page(Project(pk=project.pk, rising_talent_enabled=False), 1, 20, 0.2)

    assert sum(item.is_rising for item in page) == 4
    assert sum(item.is_rising for item in plain) == 2
    assert [item.final_score for item in page] == sorted((item.final_score for item in page), reverse=True)


@pytest.mark.django_db
def test_ranked_pages_do_not_repeat(owner, project):
    from apps.ranking.selectors import ranked_page

    seed_scores(project, 45, rising_every=5)

    ids = [item.id for number in (1, 2, 3) for item in ranked_page(project, number, 20, 0.2)]

    assert len(ids) == len(set(ids)) == 45


@pytest.mark.django_db
def test_breakdown_and_open_event(client_for, owner, project, carpentry):
    application = make_application(project, worker_with(carpentry))
    score_and_save(application.pk)

    response = client_for(owner).get(f"/api/projects/{project.pk}/applicants/{application.pk}/score/")

    assert set(response.json()) >= {"fit", "reputation", "proximity", "bonus", "penalty", "dampener"}
    assert RankingEvent.objects.filter(kind="OPEN", application=application).exists()


@pytest.mark.django_db
def test_rescore_once_per_hour(client_for, owner, project):
    client = client_for(owner)

    assert client.post(f"/api/projects/{project.pk}/rescore/").status_code == 202
    assert client.post(f"/api/projects/{project.pk}/rescore/").status_code == 429


@pytest.mark.django_db
def test_recompute_stats_counts_outcomes_and_penalties(owner, carpentry):
    worker = worker_with(carpentry)
    for outcome, on_time in (("COMPLETED", True), ("COMPLETED", False), ("ABANDONED", None)):
        done = make_project(owner, status="COMPLETED")
        make_application(
            done,
            worker,
            status="ACCEPTED",
            outcome=outcome,
            outcome_at=timezone.now(),
            delivered_on_time=on_time,
        )

    recompute_stats(worker.pk)

    stats = ProfileStats.objects.get(profile=worker)
    assert (stats.completed_count, stats.abandoned_count, stats.timed_count, stats.on_time_count) == (
        2,
        1,
        2,
        1,
    )
    assert stats.penalty_points == pytest.approx(10)
    assert TrackRecord.objects.get(profile=worker).completed_projects == 2


@pytest.mark.django_db
def test_review_ring_is_flagged_and_confirmation_cuts_weight(owner):
    first = make_member(first_name="Ring", last_name="One")
    second = make_member(first_name="Ring", last_name="Two")
    for _ in range(3):
        project = make_project(first, status="COMPLETED")
        make_application(project, second, status="ACCEPTED", outcome="COMPLETED")
        Review.objects.create(
            project=project, reviewer=first, reviewee=second, rating=5, reviewer_credibility=0.6
        )
        Review.objects.create(
            project=project, reviewer=second, reviewee=first, rating=5, reviewer_credibility=0.6
        )
    recompute_stats(first.pk)
    recompute_stats(second.pk)
    weight_before = ProfileStats.objects.get(profile=second).weighted_rating_count

    assert detect_review_rings() >= 1
    confirm_ring(Flag.objects.get(kind="REVIEW_RING"))

    stats = ProfileStats.objects.get(profile=second)
    assert stats.weighted_rating_count == pytest.approx(weight_before * 0.1, rel=0.05)


@pytest.mark.django_db
def test_platform_mean_rating_is_clamped(owner):
    worker = make_member()
    project = make_project(owner, status="COMPLETED")
    Review.objects.create(project=project, reviewer=owner, reviewee=worker, rating=5, reviewer_credibility=1)

    assert refresh_platform_mean_rating() == 4.5


@pytest.mark.django_db
def test_ban_closes_scores(owner, project, carpentry, django_capture_on_commit_callbacks):
    from apps.core.signals import profile_banned

    worker = worker_with(carpentry)
    score_and_save(make_application(project, worker).pk)

    with django_capture_on_commit_callbacks(execute=True):
        profile_banned.send(sender=None, profile=worker)

    assert not ApplicationScore.objects.get().is_open


@pytest.mark.django_db
def test_recommended_feed_prefers_skill_and_distance(client_for, owner, carpentry):
    worker = worker_with(carpentry)
    painting = SkillFactory()
    near = make_project(owner, title="Near", requirements=[(carpentry, True, None)])
    far = make_project(
        owner,
        title="Far",
        requirements=[(carpentry, True, None)],
        latitude="23.215600",
        longitude="72.636900",
    )
    make_project(owner, title="Other skill", requirements=[(painting, True, None)])

    results = client_for(worker).get("/api/projects/?recommended=true").json()["results"]

    assert [item["id"] for item in results] == [near.pk, far.pk]


@pytest.mark.django_db
def test_public_profile_shows_badges_and_rating(client_for, owner):
    from apps.verification.models import Credential

    worker = make_member()
    Credential.objects.create(
        profile=worker,
        kind="DEGREE",
        title="B.Tech",
        issuer="GTU",
        year=2019,
        level="CONFIRMED",
        badge="DIGILOCKER",
        verified_at=timezone.now() - timedelta(days=1),
    )
    project = make_project(owner, status="COMPLETED")
    make_application(project, worker, status="ACCEPTED", outcome="COMPLETED")
    Review.objects.create(project=project, reviewer=owner, reviewee=worker, rating=5, reviewer_credibility=1)
    recompute_stats(worker.pk)

    body = client_for(owner).get(f"/api/profiles/{worker.pk}/").json()

    assert body["badges"][0]["verified_by"] == "DigiLocker"
    assert body["rating"] == round(body["rating"], 1)
    assert body["completed_projects"] == 1
