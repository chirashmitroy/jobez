import pytest

from apps.core.signals import profile_banned
from apps.market.models import Project, SavedSearch
from apps.market.tests.factories import IndustryFactory, ProjectTypeFactory, SkillFactory, make_project
from apps.notifications.models import Notification
from apps.trust.models import RiskAssessment
from conftest import make_member


def project_payload(**overrides):
    carpentry = SkillFactory(name="Carpentry", slug="carpentry")
    autocad = SkillFactory(name="AutoCAD", slug="autocad")
    payload = {
        "title": "Showroom interior fit-out",
        "description": "Fit out a 2,000 sq ft showroom in Satellite.",
        "project_type": ProjectTypeFactory().pk,
        "industry": IndustryFactory().pk,
        "work_mode": "ONSITE",
        "latitude": "23.030000",
        "longitude": "72.517000",
        "payment_amount": "250000.00",
        "skill_ids": [autocad.pk],
        "mandatory_skill_ids": [carpentry.pk],
        "min_years": {str(carpentry.pk): "3.0"},
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
def test_create_project_with_requirements(member_client):
    response = member_client.post("/api/projects/", project_payload(), format="json")

    assert response.status_code == 201, response.content
    requirements = {item["skill_name"]: item for item in response.json()["requirements"]}
    assert requirements["Carpentry"]["is_mandatory"] is True
    assert requirements["Carpentry"]["min_years"] == "3.0"
    assert requirements["AutoCAD"]["is_mandatory"] is False


@pytest.mark.django_db
def test_onsite_project_needs_location(member_client):
    response = member_client.post(
        "/api/projects/", project_payload(latitude=None, longitude=None), format="json"
    )

    assert response.json() == {"detail": "On-site and hybrid projects need a location."}


@pytest.mark.django_db
def test_remote_project_needs_no_location(member_client):
    response = member_client.post(
        "/api/projects/", project_payload(work_mode="REMOTE", latitude=None, longitude=None), format="json"
    )

    assert response.status_code == 201


@pytest.mark.django_db
def test_held_project_is_hidden_and_owner_told(member_client):
    payload = project_payload(description="Contact me on whatsapp to discuss the advance payment.")

    response = member_client.post("/api/projects/", payload, format="json")

    assert response.json()["under_review"] is True
    assert Project.objects.get().is_hidden
    assert Notification.objects.filter(template_key="marketplace.project_held").exists()
    assert RiskAssessment.objects.get().object_id == Project.objects.get().pk


@pytest.mark.django_db
def test_blocked_project_is_refused(member_client):
    payload = project_payload(description="Registration fee and security deposit, pay first. WhatsApp me.")

    response = member_client.post("/api/projects/", payload, format="json")

    assert response.status_code == 400
    assert not Project.objects.exists()
    assert RiskAssessment.objects.get().decision == "BLOCK"


@pytest.mark.django_db
def test_requires_plan(signed_in):
    assert signed_in.get("/api/projects/").status_code == 403


@pytest.mark.django_db
def test_feed_excludes_own_hidden_and_inactive(member_client, member):
    other = make_member()
    visible = make_project(other, title="Visible")
    make_project(member, title="Mine")
    make_project(other, title="Hidden", is_hidden=True)
    make_project(other, title="Draft", status="DRAFT")
    make_project(other, title="Done", status="COMPLETED")

    titles = [item["title"] for item in member_client.get("/api/projects/").json()["results"]]

    assert titles == [visible.title]


@pytest.mark.django_db
def test_near_me_sorts_by_distance(member_client):
    other = make_member()
    make_project(other, title="Satellite", latitude="23.030000", longitude="72.517000")
    make_project(other, title="Navrangpura", latitude="23.036500", longitude="72.561100")
    make_project(other, title="Vadodara", latitude="22.307200", longitude="73.181200")

    results = member_client.get("/api/projects/?near=23.0365,72.5611&radius_km=10").json()["results"]

    assert [item["title"] for item in results] == ["Navrangpura", "Satellite"]
    assert results[0]["distance_km"] == 0
    assert 4 < results[1]["distance_km"] < 5


@pytest.mark.django_db
def test_feed_filters(member_client):
    other = make_member()
    python = SkillFactory(name="Python", slug="python")
    match = make_project(
        other, title="Dashboard", requirements=[(python, True, None)], payment_amount="120000"
    )
    make_project(other, title="Painting", payment_amount="20000")

    by_skill = member_client.get(f"/api/projects/?skills={python.pk}").json()["results"]
    by_payment = member_client.get("/api/projects/?min_payment=100000").json()["results"]
    by_search = member_client.get("/api/projects/?search=dash").json()["results"]

    assert [item["id"] for item in by_skill] == [match.pk]
    assert [item["id"] for item in by_payment] == [match.pk]
    assert [item["id"] for item in by_search] == [match.pk]


@pytest.mark.django_db
def test_long_search_is_rejected(member_client):
    assert member_client.get("/api/projects/?search=" + "x" * 101).status_code == 400


@pytest.mark.django_db
def test_unknown_ordering_is_ignored(member_client):
    make_project(make_member())

    response = member_client.get("/api/projects/?ordering=owner__account__email")

    assert response.status_code == 200
    assert response.json()["count"] == 1


@pytest.mark.django_db
def test_feed_query_budget(member_client, django_assert_max_num_queries):
    other = make_member()
    skill = SkillFactory()
    for index in range(25):
        make_project(other, title=f"Project {index}", requirements=[(skill, True, None)])
    member_client.get("/api/projects/")

    with django_assert_max_num_queries(6):
        response = member_client.get("/api/projects/")

    assert len(response.json()["results"]) == 20


@pytest.mark.django_db
def test_other_owner_cannot_edit_or_see_hidden(member_client):
    project = make_project(make_member(), is_hidden=True)

    assert member_client.get(f"/api/projects/{project.pk}/").status_code == 404
    assert (
        member_client.patch(f"/api/projects/{project.pk}/", {"title": "x"}, format="json").status_code == 404
    )


@pytest.mark.django_db
def test_owner_edit_replaces_requirements(member_client, member):
    old_skill = SkillFactory()
    new_skill = SkillFactory()
    project = make_project(member, requirements=[(old_skill, True, None)])

    response = member_client.patch(
        f"/api/projects/{project.pk}/",
        {"title": "Bigger showroom", "skill_ids": [new_skill.pk]},
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["title"] == "Bigger showroom"
    assert [item["skill_id"] for item in response.json()["requirements"]] == [new_skill.pk]


@pytest.mark.django_db
def test_delete_refused_with_applications(member_client, member):
    project = make_project(member, applicant_count=2)

    response = member_client.delete(f"/api/projects/{project.pk}/")

    assert response.json() == {"detail": "Projects with applications cannot be deleted."}


@pytest.mark.django_db
def test_post_limit_for_new_accounts(client_for):
    from apps.billing.tests.factories import give_active_plan
    from apps.users.tests.factories import make_profile

    newcomer = make_profile()
    give_active_plan(newcomer)
    client = client_for(newcomer)
    client.post("/api/projects/", project_payload(), format="json")

    response = client.post("/api/projects/", project_payload(title="Second"), format="json")

    assert response.status_code == 429


@pytest.mark.django_db
def test_restricted_owner_cannot_post(client_for):
    restricted = make_member(standing="RESTRICTED")

    response = client_for(restricted).post("/api/projects/", project_payload(), format="json")

    assert response.status_code == 403


@pytest.mark.django_db
def test_ban_hides_projects(django_capture_on_commit_callbacks):
    owner = make_member()
    project = make_project(owner)

    with django_capture_on_commit_callbacks(execute=True):
        profile_banned.send(sender=None, profile=owner)

    project.refresh_from_db()
    assert project.is_hidden


@pytest.mark.django_db
def test_saved_search_validation(member_client):
    bad_key = member_client.post(
        "/api/saved-searches/", {"name": "x", "query": {"owner": "1"}}, format="json"
    )
    bad_value = member_client.post(
        "/api/saved-searches/", {"name": "x", "query": {"near": "abc"}}, format="json"
    )
    good = member_client.post(
        "/api/saved-searches/", {"name": "Carpentry", "query": {"search": "fit-out"}}, format="json"
    )

    assert bad_key.status_code == 400
    assert bad_value.status_code == 400
    assert good.status_code == 201


@pytest.mark.django_db
def test_saved_search_alert_fires_only_on_match(member, django_capture_on_commit_callbacks, client_for):
    SavedSearch.objects.create(profile=member, name="Showrooms", query={"search": "showroom"})
    SavedSearch.objects.create(profile=member, name="Apps", query={"search": "mobile app"})
    SavedSearch.objects.create(
        profile=member, name="Far", query={"near": "22.3072,73.1812", "radius_km": "10"}
    )
    poster = make_member()

    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(poster).post("/api/projects/", project_payload(), format="json")

    assert response.status_code == 201
    alerts = Notification.objects.filter(recipient=member, template_key="marketplace.saved_search_match")
    assert [alert.data["saved_search_id"] for alert in alerts] == [
        SavedSearch.objects.get(name="Showrooms").pk
    ]


@pytest.mark.django_db
def test_lookups(member_client):
    SkillFactory(name="Carpentry", slug="carpentry")

    assert member_client.get("/api/skills/").json()[0]["name"] == "Carpentry"
