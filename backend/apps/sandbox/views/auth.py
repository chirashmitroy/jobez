import base64
import binascii
import hmac
import json

from django.conf import settings
from django.http import JsonResponse


def basic_auth_ok(request) -> bool:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Basic "):
        return False
    try:
        decoded = base64.b64decode(header[6:]).decode()
    except (binascii.Error, UnicodeDecodeError):
        return False
    key_id, _, secret = decoded.partition(":")
    return hmac.compare_digest(key_id, settings.SANDBOX_KEY_ID) and hmac.compare_digest(
        secret, settings.SANDBOX_KEY_SECRET
    )


def json_body(request) -> dict:
    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def unauthorised():
    return JsonResponse({"error": "unauthorised"}, status=401)
