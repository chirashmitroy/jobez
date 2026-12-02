import time

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.privacy.models import PersonalDataAccess
from apps.users.tests.factories import make_profile
from apps.workez_bridge.signing import request_signature
from apps.workez_bridge.tests.helpers import SERVICE_SECRET, WORKSPACE, give_workspace_plan, signed_call

STATE_PATH = f"/internal/workez/workspaces/{WORKSPACE}/subscription/"


@pytest.fixture(autouse=True)
def clear_replay_cache():
    cache.clear()


@pytest.mark.django_db
def test_signed_call_reads_workspace_state(profile):
    give_workspace_plan(profile)

    response = signed_call("GET", STATE_PATH)

    assert response.status_code == 200
    assert response.json()["status"] == "ACTIVE"
    assert response.json()["seats_total"] == 5
    assert response.json()["plan_code"] == "workez_team_1m"


@pytest.mark.django_db
def test_unknown_workspace_reads_none():
    response = signed_call("GET", "/internal/workez/workspaces/nothing/subscription/")

    assert response.json() == {"workspace_ref": "nothing", "status": "NONE"}


@pytest.mark.django_db
def test_unsigned_call_is_refused(api_client):
    response = api_client.get(STATE_PATH, REMOTE_ADDR="127.0.0.1")

    assert response.status_code == 403


@pytest.mark.django_db
def test_wrong_secret_is_refused():
    assert signed_call("GET", STATE_PATH, secret="x" * 40).status_code == 403


@pytest.mark.django_db
def test_old_timestamp_is_refused():
    assert signed_call("GET", STATE_PATH, timestamp=int(time.time()) - 61).status_code == 403


@pytest.mark.django_db
def test_future_timestamp_is_refused():
    assert signed_call("GET", STATE_PATH, timestamp=int(time.time()) + 61).status_code == 403


@pytest.mark.django_db
def test_replayed_signature_is_refused():
    stamp = int(time.time())

    first = signed_call("GET", STATE_PATH, timestamp=stamp)
    replay = signed_call("GET", STATE_PATH, timestamp=stamp)

    assert first.status_code == 200
    assert replay.status_code == 403


@pytest.mark.django_db
def test_tampered_body_is_refused(profile):
    stamp = str(int(time.time()))
    signature = request_signature(SERVICE_SECRET, "POST", "/internal/workez/quotes/", stamp, b"{}")
    response = APIClient().post(
        "/internal/workez/quotes/",
        data=b'{"amount": "1"}',
        content_type="application/json",
        HTTP_X_WORKEZ_TIMESTAMP=stamp,
        HTTP_X_WORKEZ_SIGNATURE=signature,
        REMOTE_ADDR="127.0.0.1",
    )

    assert response.status_code == 403


@pytest.mark.django_db
def test_call_from_outside_internal_networks_is_hidden():
    assert signed_call("GET", STATE_PATH, remote="203.0.113.9").status_code == 404


@pytest.mark.django_db
def test_internal_api_is_hidden_when_not_configured(settings):
    settings.WORKEZ_SERVICE_SECRET = ""

    assert signed_call("GET", STATE_PATH).status_code == 404


@pytest.mark.django_db
def test_support_access_is_recorded_for_staff(profile):
    staff = make_profile()
    staff.account.is_staff = True
    staff.account.save(update_fields=["is_staff"])
    payload = {
        "staff_profile_id": staff.pk,
        "owner_profile_id": profile.pk,
        "workspace_ref": WORKSPACE,
        "page": "GET /api/w/x/crm/contacts/",
        "reason": "Owner asked for help with imports",
    }
    response = signed_call("POST", "/internal/workez/data-access/", payload)
    assert response.status_code == 201
    access = PersonalDataAccess.objects.get(pk=response.json()["id"])
    assert access.account == staff.account and access.profile == profile
    assert access.reason_code == "SUPPORT_TICKET"
    assert access.page.startswith("workez:GET")


@pytest.mark.django_db
def test_support_access_refuses_non_staff(profile):
    payload = {
        "staff_profile_id": profile.pk,
        "owner_profile_id": profile.pk,
        "workspace_ref": WORKSPACE,
        "page": "x",
        "reason": "x",
    }
    response = signed_call("POST", "/internal/workez/data-access/", payload)
    assert response.status_code == 400
    assert not PersonalDataAccess.objects.exists()
