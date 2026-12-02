import pytest

from apps.core.models import AuditEntry
from apps.core.signals import application_submitted, profile_banned
from apps.interactions.models import Application, ProjectPass, Review
from apps.interactions.tests.factories import make_application
from apps.market.models import ProfileSkill, Project
from apps.market.tests.factories import SkillFactory, give_skill, make_project
from apps.notifications.models import Notification
from apps.users.tests.factories import WorkAreaFactory
from conftest import make_member

APPLY = {
    "cover_note": "I have 8 years of carpentry experience.",
    "quoted_amount": "240000",
    "timeline_days": 30,
}


@pytest.fixture
def owner():
    return make_member(first_name="Omkar")


@pytest.fixture
def project(owner):
    return make_project(owner)


@pytest.fixture
def worker_client(client_for):
    worker = make_member(first_name="Neha")
    WorkAreaFactory(profile=worker)
    return client_for(worker)


@pytest.mark.django_db
def test_apply_creates_application_and_notifies(worker_client, project, django_capture_on_commit_callbacks):
    received = []
    application_submitted.connect(
        lambda sender, application, **kwargs: received.append(application.pk), weak=False
    )

    with django_capture_on_commit_callbacks(execute=True):
        response = worker_client.post(f"/api/projects/{project.pk}/apply/", APPLY, format="json")

    assert response.status_code == 201, response.content
    project.refresh_from_db()
    assert project.applicant_count == 1
    assert received == [response.json()["id"]]
    assert Notification.objects.filter(
        recipient=project.owner, template_key="marketplace.new_application"
    ).exists()
    assert "score" not in response.json()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("setup", "message"),
    [
        ("own", "You cannot apply to your own project."),
        ("hidden", "This project is not open for applications."),
        ("completed", "This project is not open for applications."),
        ("twice", "You already applied to this project."),
        ("passed", "You passed on this project."),
        ("no_area", "Add a work area to apply to on-site projects"),
    ],
)
def test_apply_refusals(client_for, owner, setup, message):
    worker = owner if setup == "own" else make_member()
    if setup != "no_area":
        WorkAreaFactory(profile=worker)
    project = make_project(
        owner, is_hidden=setup == "hidden", status="COMPLETED" if setup == "completed" else "ACTIVE"
    )
    if setup == "twice":
        make_application(project, worker)
    if setup == "passed":
        ProjectPass.objects.create(profile=worker, project=project)

    response = client_for(worker).post(f"/api/projects/{project.pk}/apply/", APPLY, format="json")

    if setup == "hidden":
        assert response.status_code == 404
    else:
        assert response.json() == {"detail": message}


@pytest.mark.django_db
def test_scam_application_blocked(client_for, project):
    sameer = make_member(first_name="Sameer")
    sameer.account.date_joined = sameer.created_at
    sameer.account.save()
    WorkAreaFactory(profile=sameer)
    note = "Pay the registration fee first and WhatsApp me on 98765 43210"

    response = client_for(sameer).post(
        f"/api/projects/{project.pk}/apply/", {**APPLY, "cover_note": note}, format="json"
    )

    assert response.status_code == 400
    assert not Application.objects.exists()


@pytest.mark.django_db
def test_held_application_is_hidden_and_owner_not_told(worker_client, project):
    note = "Message me on telegram, I need a security deposit."

    response = worker_client.post(
        f"/api/projects/{project.pk}/apply/", {**APPLY, "cover_note": note}, format="json"
    )

    assert response.status_code == 201
    assert Application.objects.get().is_hidden
    assert not Notification.objects.filter(template_key="marketplace.new_application").exists()


@pytest.mark.django_db
def test_feed_hides_applied_and_passed(worker_client, owner):
    applied = make_project(owner, title="Applied")
    passed = make_project(owner, title="Passed")
    open_project = make_project(owner, title="Open")
    worker_client.post(f"/api/projects/{applied.pk}/apply/", APPLY, format="json")
    worker_client.post(f"/api/projects/{passed.pk}/pass/")

    titles = [item["title"] for item in worker_client.get("/api/projects/").json()["results"]]

    assert titles == [open_project.title]


@pytest.mark.django_db
def test_pass_refused_after_applying(worker_client, project):
    worker_client.post(f"/api/projects/{project.pk}/apply/", APPLY, format="json")

    assert worker_client.post(f"/api/projects/{project.pk}/pass/").status_code == 400


@pytest.mark.django_db
def test_owner_decides_and_it_is_audited(client_for, owner, project):
    application = make_application(project, make_member())
    owner_client = client_for(owner)

    shortlisted = owner_client.patch(
        f"/api/applications/{application.pk}/", {"status": "SHORTLISTED"}, format="json"
    )
    accepted = owner_client.patch(
        f"/api/applications/{application.pk}/", {"status": "ACCEPTED"}, format="json"
    )
    back = owner_client.patch(
        f"/api/applications/{application.pk}/", {"status": "SHORTLISTED"}, format="json"
    )

    assert shortlisted.json()["status"] == "SHORTLISTED"
    assert accepted.json()["status"] == "ACCEPTED"
    assert back.status_code == 400
    assert (
        AuditEntry.objects.filter(stream=f"project:{project.pk}", action="application.decided").count() == 2
    )
    assert Notification.objects.filter(recipient=application.applicant).count() == 2


@pytest.mark.django_db
def test_applicant_cannot_decide(client_for, project):
    applicant = make_member()
    application = make_application(project, applicant)

    response = client_for(applicant).patch(
        f"/api/applications/{application.pk}/", {"status": "ACCEPTED"}, format="json"
    )

    assert response.status_code == 404


@pytest.mark.django_db
def test_complete_requires_outcome_for_every_accepted(client_for, owner, project):
    first = make_application(project, make_member(), status="ACCEPTED")
    second = make_application(project, make_member(), status="ACCEPTED")
    owner_client = client_for(owner)

    partial = owner_client.post(
        f"/api/projects/{project.pk}/complete/",
        {"outcomes": [{"application_id": first.pk, "outcome": "COMPLETED"}]},
        format="json",
    )
    full = owner_client.post(
        f"/api/projects/{project.pk}/complete/",
        {
            "outcomes": [
                {"application_id": first.pk, "outcome": "COMPLETED", "delivered_on_time": True},
                {"application_id": second.pk, "outcome": "ABANDONED"},
            ]
        },
        format="json",
    )

    assert partial.json() == {"detail": "Give an outcome for every accepted application."}
    assert full.json()["status"] == "COMPLETED"
    first.refresh_from_db()
    assert (first.outcome, first.delivered_on_time) == ("COMPLETED", True)


def completed_with(owner, provider, skill=None, outcome="COMPLETED"):
    requirements = [(skill, True, None)] if skill else []
    project = make_project(owner, requirements=requirements, status="COMPLETED")
    make_application(project, provider, status="ACCEPTED", outcome=outcome)
    return project


@pytest.mark.django_db
def test_reviews_both_directions_once(client_for, owner):
    provider = make_member()
    skill = SkillFactory()
    give_skill(provider, skill)
    project = completed_with(owner, provider, skill)

    by_owner = client_for(owner).post(
        f"/api/projects/{project.pk}/reviews/", {"reviewee_id": provider.pk, "rating": 5}, format="json"
    )
    by_provider = client_for(provider).post(
        f"/api/projects/{project.pk}/reviews/", {"reviewee_id": owner.pk, "rating": 4}, format="json"
    )
    again = client_for(owner).post(
        f"/api/projects/{project.pk}/reviews/", {"reviewee_id": provider.pk, "rating": 1}, format="json"
    )

    assert by_owner.status_code == 201
    assert by_provider.status_code == 201
    assert again.json() == {"detail": "You already reviewed this person for this project."}
    assert Review.objects.get(reviewee=provider).reviewer_credibility == 0.2
    assert ProfileSkill.objects.get(profile=provider, skill=skill).platform_verified


@pytest.mark.django_db
def test_low_rating_does_not_platform_verify(client_for, owner):
    provider = make_member()
    skill = SkillFactory()
    give_skill(provider, skill)
    project = completed_with(owner, provider, skill)

    client_for(owner).post(
        f"/api/projects/{project.pk}/reviews/", {"reviewee_id": provider.pk, "rating": 3}, format="json"
    )

    assert not ProfileSkill.objects.get(profile=provider, skill=skill).platform_verified


@pytest.mark.django_db
def test_review_refusals(client_for, owner):
    provider = make_member()
    stranger = make_member()
    open_project = make_project(owner)
    make_application(open_project, provider, status="ACCEPTED")
    done = completed_with(owner, provider)

    not_completed = client_for(owner).post(
        f"/api/projects/{open_project.pk}/reviews/", {"reviewee_id": provider.pk, "rating": 5}, format="json"
    )
    not_party = client_for(stranger).post(
        f"/api/projects/{done.pk}/reviews/", {"reviewee_id": owner.pk, "rating": 1}, format="json"
    )

    assert not_completed.json() == {"detail": "Reviews open when the project is completed."}
    assert not_party.json() == {"detail": "You can only review the people you worked with on this project."}


@pytest.mark.django_db
def test_ban_hides_applications_and_warns_contacts(owner, project, django_capture_on_commit_callbacks):
    scammer = make_member()
    make_application(project, scammer)

    with django_capture_on_commit_callbacks(execute=True):
        profile_banned.send(sender=None, profile=scammer)

    assert Application.objects.get().is_hidden
    assert Notification.objects.filter(recipient=owner, template_key="trust.ban_cascade").count() == 1


@pytest.mark.django_db
def test_my_applications_never_show_score(worker_client, project):
    worker_client.post(f"/api/projects/{project.pk}/apply/", APPLY, format="json")

    item = worker_client.get("/api/applications/").json()["results"][0]

    assert set(item) == {
        "id",
        "project",
        "project_title",
        "status",
        "cover_note",
        "quoted_amount",
        "timeline_days",
        "outcome",
        "payment_status_note",
        "created_at",
    }


@pytest.mark.django_db
def test_project_statuses():
    assert Project.Status.COMPLETED == "COMPLETED"
