from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils.module_loading import import_string
from rest_framework.authentication import CSRFCheck
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.settings import api_settings

ACCESS_COOKIE = "access"
REFRESH_COOKIE = "refresh"


def no_response(request):
    return None


def enforce_csrf(request):
    check = CSRFCheck(no_response)
    check.process_request(request)
    reason = check.process_view(request, None, (), {})
    if reason:
        raise PermissionDenied(f"CSRF Failed: {reason}")


def active_account(account_id):
    account = get_user_model().objects.select_related("profile").filter(pk=account_id).first()
    if account is None or not account.is_active:
        raise AuthenticationFailed("Sign in to continue.")
    return account


def run_request_gates(path: str, account) -> None:
    for gate_path in settings.REQUEST_GATES:
        refusal = import_string(gate_path)(path, account)
        if refusal:
            raise PermissionDenied(refusal)


class CookieJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        raw_token = request.COOKIES.get(ACCESS_COOKIE)
        if not raw_token:
            return None
        try:
            validated_token = self.get_validated_token(raw_token)
        except (InvalidToken, TokenError) as error:
            raise AuthenticationFailed("Sign in to continue.") from error
        account = active_account(validated_token[api_settings.USER_ID_CLAIM])
        enforce_csrf(request)
        run_request_gates(request.path, account)
        return account, validated_token

    def authenticate_header(self, request):
        return "Cookie"
