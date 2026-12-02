import requests
from django.conf import settings

from apps.core.exceptions import RuleBroken

TIMEOUT_SECONDS = 10


def sandbox_url(path: str) -> str:
    return f"{settings.SANDBOX_BASE_URL.rstrip('/')}{path}"


def sandbox_request(method: str, path: str, payload: dict | None = None, token: str | None = None) -> dict:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    auth = None if token else (settings.SANDBOX_KEY_ID, settings.SANDBOX_KEY_SECRET)
    try:
        response = requests.request(
            method, sandbox_url(path), json=payload, auth=auth, headers=headers, timeout=TIMEOUT_SECONDS
        )
    except requests.RequestException as error:
        raise RuleBroken("The provider is not reachable. Try again shortly.") from error
    if not response.ok:
        raise RuleBroken("The provider refused the request.")
    return response.json()
