import logging
import re
import time
import uuid

from apps.core.request_context import current_request_id

REQUEST_ID_HEADER = "X-Request-ID"
VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
API_CONTENT_SECURITY_POLICY = "default-src 'none'; frame-ancestors 'none'"
API_PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=()"

request_logger = logging.getLogger("fmc.request")


def pick_request_id(request):
    incoming = request.headers.get(REQUEST_ID_HEADER, "")
    if VALID_REQUEST_ID.match(incoming):
        return incoming
    return uuid.uuid4().hex


def signed_in_account_id(request):
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return user.pk
    return None


class RequestIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = pick_request_id(request)
        request.request_id = request_id
        token = current_request_id.set(request_id)
        started = time.monotonic()
        try:
            response = self.get_response(request)
            response[REQUEST_ID_HEADER] = request_id
            request_logger.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.path,
                    "status": response.status_code,
                    "duration_ms": round((time.monotonic() - started) * 1000, 1),
                    "account_id": signed_in_account_id(request),
                },
            )
            return response
        finally:
            current_request_id.reset(token)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/api/"):
            response["Content-Security-Policy"] = API_CONTENT_SECURITY_POLICY
            response["Permissions-Policy"] = API_PERMISSIONS_POLICY
        return response
