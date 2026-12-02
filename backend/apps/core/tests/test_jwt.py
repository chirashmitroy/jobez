from datetime import timedelta

import jwt
import pytest
from django.conf import settings
from django.test import override_settings
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError

from apps.core.jwt import FmcAccessToken, current_key_id, key_id_for
from apps.users.services.tokens import issue_tokens
from apps.users.tests.factories import make_profile
from config.jwt_keys import generate_key_pair

OLD_PRIVATE, OLD_PUBLIC = generate_key_pair()


@pytest.mark.django_db
def test_access_token_carries_the_claims_work_ez_needs(client):
    profile = make_profile(first_name="Meera", last_name="Iyer")
    raw = str(issue_tokens(profile.account).access_token)
    header = jwt.get_unverified_header(raw)
    claims = jwt.decode(raw, settings.JWT_PUBLIC_KEY, algorithms=["RS256"], audience="workez", issuer="fmc")
    assert header == {"alg": "RS256", "typ": "JWT", "kid": current_key_id()}
    assert claims["sub"] == str(profile.pk)
    assert (claims["email"], claims["name"], claims["standing"]) == (
        profile.account.email,
        "Meera Iyer",
        "NORMAL",
    )
    assert set(claims["aud"]) == {"fmc", "workez"}
    assert claims["staff"] is False
    assert 14 * 60 <= claims["exp"] - claims["iat"] <= 15 * 60
    keys = client.get("/api/auth/jwks/").json()["keys"]
    assert [key["kid"] for key in keys] == [current_key_id()]
    assert keys[0]["kty"] == "RSA" and keys[0]["alg"] == "RS256" and "d" not in keys[0]


@pytest.mark.django_db
def test_staff_accounts_carry_the_staff_claim():
    profile = make_profile()
    profile.account.is_staff = True
    profile.account.save(update_fields=["is_staff"])
    raw = str(issue_tokens(profile.account).access_token)
    claims = jwt.decode(raw, settings.JWT_PUBLIC_KEY, algorithms=["RS256"], audience="workez", issuer="fmc")
    assert claims["staff"] is True


def signed_with(private_pem, public_pem, **claims):
    payload = {
        "token_type": "access",
        "user_id": 1,
        "jti": "x",
        "iss": "fmc",
        "aud": ["fmc", "workez"],
        "exp": timezone.now() + timedelta(minutes=5),
        **claims,
    }
    return jwt.encode(payload, private_pem, algorithm="RS256", headers={"kid": key_id_for(public_pem)})


def test_previous_key_is_accepted_for_its_window_only():
    raw = signed_with(OLD_PRIVATE, OLD_PUBLIC)
    with override_settings(
        JWT_PREVIOUS_PUBLIC_KEY=OLD_PUBLIC,
        JWT_PREVIOUS_KEY_UNTIL=(timezone.now() + timedelta(days=7)).isoformat(),
    ):
        assert FmcAccessToken(raw)["user_id"] == 1
    with override_settings(
        JWT_PREVIOUS_PUBLIC_KEY=OLD_PUBLIC,
        JWT_PREVIOUS_KEY_UNTIL=(timezone.now() - timedelta(minutes=1)).isoformat(),
    ):
        with pytest.raises(TokenError):
            FmcAccessToken(raw)


def test_unknown_key_and_hs256_forgeries_are_refused():
    with pytest.raises(TokenError):
        FmcAccessToken(signed_with(OLD_PRIVATE, OLD_PUBLIC))
    forged = jwt.encode(
        {
            "token_type": "access",
            "user_id": 1,
            "jti": "y",
            "iss": "fmc",
            "aud": "fmc",
            "exp": timezone.now() + timedelta(minutes=5),
        },
        settings.SECRET_KEY,
        algorithm="HS256",
        headers={"kid": current_key_id()},
    )
    with pytest.raises(TokenError):
        FmcAccessToken(forged)
