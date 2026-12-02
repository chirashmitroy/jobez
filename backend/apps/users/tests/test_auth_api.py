from unittest import mock

import pytest
from rest_framework.test import APIClient

from apps.users.models import Account, Profile
from apps.users.tests.factories import make_profile
from conftest import give_consent

GOOGLE_VERIFY = "apps.users.google.id_token.verify_oauth2_token"
CLAIMS = {
    "email": "Riya.Shah@Example.com",
    "email_verified": True,
    "given_name": "Riya",
    "family_name": "Shah",
    "picture": "https://lh3.googleusercontent.com/a/photo",
}


def csrf_client():
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf/")
    client.defaults["HTTP_X_CSRFTOKEN"] = client.cookies["csrftoken"].value
    return client


def google_sign_in(client, claims=CLAIMS):
    with mock.patch(GOOGLE_VERIFY, return_value=claims):
        return client.post("/api/auth/google/", {"id_token": "fake-token"}, format="json")


@pytest.mark.django_db
def test_csrf_endpoint_sets_readable_cookie():
    client = APIClient()
    response = client.get("/api/auth/csrf/")

    assert response.status_code == 204
    assert not client.cookies["csrftoken"]["httponly"]


@pytest.mark.django_db
def test_google_sign_in_creates_profile_and_sets_cookies():
    client = csrf_client()

    response = google_sign_in(client)

    assert response.status_code == 200
    body = response.json()
    assert body["profile"]["first_name"] == "Riya"
    assert body["profile"]["email"] == "riya.shah@example.com"
    assert body["phone_verified"] is False
    assert body["kyc_status"] == "NONE"
    assert client.cookies["access"]["httponly"]
    assert client.cookies["refresh"]["httponly"]
    assert client.cookies["access"]["samesite"] == "Lax"
    assert client.cookies["refresh"]["path"] == "/api/auth/"
    assert not Account.objects.get().has_usable_password()


@pytest.mark.django_db
def test_tokens_never_appear_in_response_body():
    client = csrf_client()

    response = google_sign_in(client)

    text = response.content.decode()
    assert client.cookies["access"].value not in text
    assert client.cookies["refresh"].value not in text


@pytest.mark.django_db
def test_second_sign_in_reuses_account():
    google_sign_in(csrf_client())
    google_sign_in(csrf_client())

    assert Account.objects.count() == 1


@pytest.mark.django_db
def test_google_sign_in_requires_csrf_header():
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf/")

    response = google_sign_in(client)

    assert response.status_code == 403


@pytest.mark.django_db
def test_google_sign_in_rejects_bad_token():
    client = csrf_client()
    with mock.patch(GOOGLE_VERIFY, side_effect=ValueError("bad")):
        response = client.post("/api/auth/google/", {"id_token": "bad"}, format="json")

    assert response.status_code == 401
    assert response.json() == {"detail": "Google sign-in failed"}


@pytest.mark.django_db
def test_google_sign_in_requires_verified_email():
    response = google_sign_in(csrf_client(), {**CLAIMS, "email_verified": False})

    assert response.status_code == 401


@pytest.mark.django_db
def test_google_sign_in_refuses_inactive_account():
    profile = make_profile()
    profile.account.is_active = False
    profile.account.save()

    response = google_sign_in(csrf_client(), {**CLAIMS, "email": profile.account.email})

    assert response.status_code == 403


@pytest.mark.django_db
def test_google_sign_in_is_throttled():
    client = csrf_client()
    statuses = []
    with mock.patch(GOOGLE_VERIFY, side_effect=ValueError("bad")):
        for _ in range(11):
            statuses.append(client.post("/api/auth/google/", {"id_token": "x"}, format="json").status_code)

    assert statuses[-1] == 429


@pytest.mark.django_db
def test_me_works_with_cookies_only():
    client = csrf_client()
    google_sign_in(client)
    give_consent(Profile.objects.get(last_name="Shah"))

    response = client.get("/api/auth/me/")

    assert response.status_code == 200
    assert response.json()["profile"]["last_name"] == "Shah"


@pytest.mark.django_db
def test_me_without_cookies_is_401():
    assert APIClient().get("/api/auth/me/").status_code == 401


@pytest.mark.django_db
def test_bearer_header_is_not_accepted():
    client = csrf_client()
    google_sign_in(client)
    token = client.cookies["access"].value

    response = APIClient().get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {token}")

    assert response.status_code == 401


@pytest.mark.django_db
def test_unsafe_request_without_csrf_header_is_403(signed_in):
    del signed_in.defaults["HTTP_X_CSRFTOKEN"]

    response = signed_in.patch("/api/auth/me/", {"bio": "hi"}, format="json")

    assert response.status_code == 403


@pytest.mark.django_db
def test_patch_me_cleans_text_and_ignores_read_only_fields(signed_in):
    response = signed_in.patch(
        "/api/auth/me/",
        {"bio": "<b>Carpenter</b> & builder", "standing": "NORMAL", "kyc_status": "VERIFIED"},
        format="json",
    )

    assert response.status_code == 200
    signed_in.profile.refresh_from_db()
    assert signed_in.profile.bio == "Carpenter & builder"
    assert signed_in.profile.kyc_status == "NONE"


@pytest.mark.django_db
def test_inactive_account_cookie_is_rejected(signed_in):
    signed_in.profile.account.is_active = False
    signed_in.profile.account.save()

    assert signed_in.get("/api/auth/me/").status_code == 401


@pytest.mark.django_db
def test_refresh_rotates_and_blacklists_old_token(signed_in):
    old_refresh = signed_in.cookies["refresh"].value

    response = signed_in.post("/api/auth/refresh/")

    assert response.status_code == 204
    assert signed_in.cookies["refresh"].value != old_refresh
    signed_in.cookies["refresh"] = old_refresh
    assert signed_in.post("/api/auth/refresh/").status_code in (401, 403)


@pytest.mark.django_db
def test_refresh_refused_for_inactive_account(signed_in):
    signed_in.profile.account.is_active = False
    signed_in.profile.account.save()

    assert signed_in.post("/api/auth/refresh/").status_code == 401


@pytest.mark.django_db
def test_logout_clears_cookies_and_blacklists_refresh(signed_in):
    old_refresh = signed_in.cookies["refresh"].value

    response = signed_in.post("/api/auth/logout/")

    assert response.status_code == 204
    assert signed_in.cookies["access"].value == ""
    signed_in.cookies["refresh"] = old_refresh
    assert signed_in.post("/api/auth/refresh/").status_code in (401, 403)


@pytest.mark.django_db
def test_secure_cookie_flag_follows_setting(settings):
    settings.COOKIE_SECURE = True
    client = csrf_client()

    google_sign_in(client)

    assert client.cookies["access"]["secure"]
    assert client.cookies["refresh"]["secure"]


@pytest.mark.django_db
def test_dev_login_is_not_registered_without_debug():
    assert csrf_client().post("/api/auth/dev-login/", {"email": "a@b.co"}).status_code == 404
