import pytest
from django.utils import timezone

from apps.core.signals import kyc_name_mismatch
from apps.core.sms import last_dummy_sms
from apps.core.validators import gstin_check_character
from apps.users.tests.factories import make_profile

PHONE = "+919812345678"


def sent_code(phone=PHONE):
    return last_dummy_sms(phone)[-6:]


@pytest.fixture
def unverified(db):
    return make_profile(phone_verified=False)


@pytest.fixture
def client(client_for, unverified):
    return client_for(unverified)


def test_phone_otp_flow_verifies_phone(client, unverified):
    assert client.post("/api/me/phone/send-otp/", {"phone": "98123 45678"}, format="json").status_code == 200

    response = client.post("/api/me/phone/verify/", {"phone": PHONE, "otp": sent_code()}, format="json")

    assert response.status_code == 200
    unverified.refresh_from_db()
    assert unverified.phone == PHONE
    assert unverified.phone_verified_at is not None


def test_wrong_otp_is_refused_and_counted(client):
    client.post("/api/me/phone/send-otp/", {"phone": PHONE}, format="json")
    wrong = "000000" if sent_code() != "000000" else "111111"

    responses = [
        client.post("/api/me/phone/verify/", {"phone": PHONE, "otp": wrong}, format="json") for _ in range(6)
    ]

    assert responses[0].json() == {"detail": "Wrong code."}
    assert responses[5].json() == {"detail": "Too many wrong attempts. Ask for a new code."}


def test_resend_within_a_minute_is_refused(client):
    client.post("/api/me/phone/send-otp/", {"phone": PHONE}, format="json")

    response = client.post("/api/me/phone/send-otp/", {"phone": PHONE}, format="json")

    assert response.status_code == 429


def test_daily_send_limit(client, settings):
    from django.core.cache import cache

    for _ in range(5):
        cache.delete(f"otp_resend:{PHONE}")
        assert client.post("/api/me/phone/send-otp/", {"phone": PHONE}, format="json").status_code == 200
    cache.delete(f"otp_resend:{PHONE}")

    response = client.post("/api/me/phone/send-otp/", {"phone": PHONE}, format="json")

    assert response.status_code == 429


def test_expired_code_is_refused(client):
    response = client.post("/api/me/phone/verify/", {"phone": PHONE, "otp": "123456"}, format="json")

    assert response.json() == {"detail": "Code expired. Ask for a new one."}


def test_phone_verified_on_another_profile_is_refused(client):
    make_profile(phone=PHONE, phone_verified_at=timezone.now(), phone_verified=False)

    response = client.post("/api/me/phone/send-otp/", {"phone": PHONE}, format="json")

    assert response.status_code == 400
    assert "already verified" in response.json()["detail"]


def test_invalid_phone_is_rejected(client):
    response = client.post("/api/me/phone/send-otp/", {"phone": "12345"}, format="json")

    assert response.status_code == 400
    assert "phone" in response.json()


def test_otp_is_stored_hashed(client):
    from django.core.cache import cache

    client.post("/api/me/phone/send-otp/", {"phone": PHONE}, format="json")
    stored = cache.get(f"otp:{client.profile.pk}:{PHONE}")

    assert sent_code() not in str(stored)


def test_kyc_verified_when_names_match(client, unverified):
    assert client.post("/api/me/kyc/start/").status_code == 200

    response = client.post("/api/me/kyc/complete/", {"code": "verified:Asha Patel"}, format="json")

    assert response.json() == {"kyc_status": "VERIFIED"}
    unverified.refresh_from_db()
    assert unverified.kyc_verified_name == "Asha Patel"


def test_kyc_name_mismatch_fails_and_raises_flag_signal(
    client, unverified, django_capture_on_commit_callbacks
):
    received = []
    kyc_name_mismatch.connect(lambda sender, profile, **kwargs: received.append(profile), weak=False)
    client.post("/api/me/kyc/start/")

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post("/api/me/kyc/complete/", {"code": "verified:Someone Else"}, format="json")

    assert response.json() == {"kyc_status": "FAILED"}
    assert received == [unverified]


def test_kyc_complete_without_start_is_refused(client):
    response = client.post("/api/me/kyc/complete/", {"code": "verified:Asha Patel"}, format="json")

    assert response.status_code == 400


def gstin(first_fourteen):
    return first_fourteen + gstin_check_character(first_fourteen)


def test_gstin_verified(client, unverified):
    value = gstin("24AAPFU0939F1Z")

    response = client.post("/api/me/gstin/verify/", {"gstin": value}, format="json")

    assert response.status_code == 200
    unverified.refresh_from_db()
    assert unverified.gstin == value
    assert unverified.gstin_verified_at is not None


def test_gstin_with_bad_check_digit_is_refused(client):
    response = client.post("/api/me/gstin/verify/", {"gstin": "24AAPFU0939F1ZZ"}, format="json")

    assert response.status_code == 400


def test_cancelled_gstin_is_refused(client):
    first_fourteen = next(
        f"24AAPFU{number:04d}F1Z"
        for number in range(10000)
        if gstin_check_character(f"24AAPFU{number:04d}F1Z") == "9"
    )

    response = client.post("/api/me/gstin/verify/", {"gstin": first_fourteen + "9"}, format="json")

    assert response.json() == {"detail": "This GSTIN is not active."}
