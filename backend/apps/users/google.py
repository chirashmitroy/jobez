from django.conf import settings
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from apps.core.exceptions import SignInFailed

GOOGLE_FAILED = "Google sign-in failed"


def verify_google_token(token: str) -> dict:
    try:
        claims = id_token.verify_oauth2_token(token, google_requests.Request(), settings.GOOGLE_CLIENT_ID)
    except ValueError as error:
        raise SignInFailed(GOOGLE_FAILED) from error
    if not claims.get("email") or not claims.get("email_verified"):
        raise SignInFailed(GOOGLE_FAILED)
    return claims
