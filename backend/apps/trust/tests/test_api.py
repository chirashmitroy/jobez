import pytest

from apps.core.signals import content_moderated
from apps.trust.models import Report
from apps.trust.services.risk import assess_content
from apps.trust.services.strikes import issue_strike
from apps.users.tests.factories import make_profile


@pytest.fixture
def staff_client(client_for):
    staff = make_profile(first_name="Mod")
    staff.account.is_staff = True
    staff.account.save()
    return client_for(staff)


@pytest.mark.django_db
def test_create_report(signed_in):
    target = make_profile(first_name="Target")

    response = signed_in.post(
        "/api/reports/",
        {
            "target_profile_id": target.pk,
            "content_type": "PROFILE",
            "reason": "SCAM",
            "details": "<b>fee</b>",
        },
        format="json",
    )

    assert response.status_code == 201
    assert Report.objects.get().details == "fee"


@pytest.mark.django_db
def test_queue_is_staff_only(signed_in):
    assert signed_in.get("/api/trust/queue/").status_code == 403


@pytest.mark.django_db
def test_queue_lists_reports_held_content_and_flags(staff_client):
    author = make_profile()
    assess_content(author, "PROJECT", 99, "registration fee please")
    Report.objects.create(
        reporter=make_profile(), target_profile=author, content_type="PROFILE", reason="SPAM"
    )

    body = staff_client.get("/api/trust/queue/").json()

    assert len(body["reports"]) == 1
    assert len(body["held_content"]) == 1


@pytest.mark.django_db
def test_allowing_held_content_announces_visibility(staff_client, django_capture_on_commit_callbacks):
    received = []
    content_moderated.connect(lambda sender, **kwargs: received.append(kwargs), weak=False)
    assessment = assess_content(make_profile(), "PROJECT", 42, "registration fee please").assessment

    with django_capture_on_commit_callbacks(execute=True):
        response = staff_client.post(f"/api/trust/queue/content/{assessment.pk}/decide/", {"action": "allow"})

    assert response.status_code == 200
    assert received[0]["object_id"] == 42
    assert received[0]["visible"] is True


@pytest.mark.django_db
def test_my_strikes_and_appeal(signed_in):
    strike = issue_strike(signed_in.profile, "spam", None, None)

    assert signed_in.get("/api/me/strikes/").json()[0]["level"] == "WARNING"
    response = signed_in.post(f"/api/strikes/{strike.pk}/appeal/", {"text": "I disagree."}, format="json")
    assert response.status_code == 201


@pytest.mark.django_db
def test_cannot_appeal_someone_elses_strike(signed_in):
    strike = issue_strike(make_profile(), "spam", None, None)

    response = signed_in.post(f"/api/strikes/{strike.pk}/appeal/", {"text": "x"}, format="json")

    assert response.status_code == 404


@pytest.mark.django_db
def test_metrics(staff_client):
    issue_strike(make_profile(), "spam", None, None)

    body = staff_client.get("/api/trust/metrics/?days=30").json()

    assert body["strikes_by_level"] == {"WARNING": 1}
