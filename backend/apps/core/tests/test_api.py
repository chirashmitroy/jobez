from unittest import mock

import pytest

from apps.core.tasks import beat_heartbeat

HEALTH_URL = "/api/health/"


@pytest.mark.django_db
def test_health_returns_ok(client):
    response = client.get(HEALTH_URL)

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "beat": "stale"}
    beat_heartbeat()
    assert client.get(HEALTH_URL).json() == {"status": "ok", "beat": "ok"}


@pytest.mark.django_db
def test_health_reports_unavailable_when_database_is_down(client):
    with mock.patch("apps.core.views.database_is_up", return_value=False):
        response = client.get(HEALTH_URL)

    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"


@pytest.mark.django_db
def test_health_reports_unavailable_when_cache_is_down(client):
    with mock.patch("apps.core.views.cache_is_up", return_value=False):
        response = client.get(HEALTH_URL)

    assert response.status_code == 503


@pytest.mark.django_db
def test_api_responses_carry_security_headers(client):
    response = client.get(HEALTH_URL)

    assert response["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert response["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
    assert response["X-Frame-Options"] == "DENY"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Referrer-Policy"] == "same-origin"


@pytest.mark.django_db
def test_request_id_is_generated(client):
    response = client.get(HEALTH_URL)

    assert len(response["X-Request-ID"]) == 32


@pytest.mark.django_db
def test_valid_incoming_request_id_is_kept(client):
    response = client.get(HEALTH_URL, headers={"X-Request-ID": "abc-123-def-456"})

    assert response["X-Request-ID"] == "abc-123-def-456"


@pytest.mark.django_db
def test_unsafe_incoming_request_id_is_replaced(client):
    response = client.get(HEALTH_URL, headers={"X-Request-ID": "bad\nid<script>"})

    assert response["X-Request-ID"] != "bad\nid<script>"
    assert len(response["X-Request-ID"]) == 32


def test_unknown_api_path_is_404(client):
    response = client.get("/api/does-not-exist/")

    assert response.status_code == 404
