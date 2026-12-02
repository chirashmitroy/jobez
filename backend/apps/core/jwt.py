import hashlib
from datetime import timedelta

import jwt
from cryptography.hazmat.primitives import serialization
from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from jwt.algorithms import RSAAlgorithm
from rest_framework_simplejwt.exceptions import TokenBackendError, TokenBackendExpiredToken
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

ALGORITHM = "RS256"
OWN_AUDIENCE = "fmc"


def key_id_for(public_pem: str) -> str:
    return hashlib.sha256(public_pem.strip().encode()).hexdigest()[:16]


def current_key_id() -> str:
    return settings.JWT_KEY_ID or key_id_for(settings.JWT_PUBLIC_KEY)


def previous_key_valid() -> bool:
    until = parse_datetime(settings.JWT_PREVIOUS_KEY_UNTIL or "")
    return bool(settings.JWT_PREVIOUS_PUBLIC_KEY) and until is not None and until > timezone.now()


def verifying_keys() -> dict:
    keys = {current_key_id(): settings.JWT_PUBLIC_KEY}
    if previous_key_valid():
        previous = settings.JWT_PREVIOUS_PUBLIC_KEY
        keys[settings.JWT_PREVIOUS_KEY_ID or key_id_for(previous)] = previous
    return keys


def jwks() -> dict:
    keys = []
    for kid, pem in verifying_keys().items():
        jwk = RSAAlgorithm.to_jwk(serialization.load_pem_public_key(pem.encode()), as_dict=True)
        keys.append({**jwk, "kid": kid, "use": "sig", "alg": ALGORITHM})
    return {"keys": keys}


class KeyRingBackend:
    def get_leeway(self) -> timedelta:
        return timedelta(seconds=0)

    def encode(self, payload: dict) -> str:
        claims = {**payload, "iss": settings.JWT_ISSUER, "aud": list(settings.JWT_AUDIENCE)}
        return jwt.encode(
            claims, settings.JWT_PRIVATE_KEY, algorithm=ALGORITHM, headers={"kid": current_key_id()}
        )

    def verifying_key(self, token: str) -> str:
        try:
            kid = jwt.get_unverified_header(token).get("kid", "")
        except jwt.InvalidTokenError as error:
            raise TokenBackendError("Token is invalid") from error
        key = verifying_keys().get(kid)
        if key is None:
            raise TokenBackendError("Token is invalid")
        return key

    def decode(self, token: str, verify: bool = True) -> dict:
        try:
            return jwt.decode(
                token,
                self.verifying_key(token),
                algorithms=[ALGORITHM],
                audience=OWN_AUDIENCE,
                issuer=settings.JWT_ISSUER,
                options={"verify_signature": verify, "verify_aud": verify, "verify_exp": verify},
            )
        except jwt.ExpiredSignatureError as error:
            raise TokenBackendExpiredToken("Token is expired") from error
        except jwt.InvalidTokenError as error:
            raise TokenBackendError("Token is invalid") from error


KEY_RING = KeyRingBackend()


class FmcAccessToken(AccessToken):
    def get_token_backend(self):
        return KEY_RING


class FmcRefreshToken(RefreshToken):
    access_token_class = FmcAccessToken

    def get_token_backend(self):
        return KEY_RING

    @classmethod
    def for_user(cls, user):
        token = super().for_user(user)
        profile = user.profile
        token["sub"] = str(profile.pk)
        token["email"] = user.email
        token["name"] = profile.full_name
        token["standing"] = profile.standing
        token["staff"] = bool(user.is_staff)
        return token
