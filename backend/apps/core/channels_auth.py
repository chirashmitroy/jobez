from http.cookies import SimpleCookie

from channels.db import database_sync_to_async
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.utils.module_loading import import_string
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings

from apps.core.authentication import ACCESS_COOKIE
from apps.core.jwt import FmcAccessToken

BANNED = "BANNED"


def access_cookie_from(scope):
    for name, value in scope.get("headers", []):
        if name == b"cookie":
            cookie = SimpleCookie()
            cookie.load(value.decode("latin-1"))
            if ACCESS_COOKIE in cookie:
                return cookie[ACCESS_COOKIE].value
    return None


def account_for_token(raw_token):
    try:
        token = FmcAccessToken(raw_token)
    except TokenError:
        return AnonymousUser()
    account = (
        get_user_model()
        .objects.select_related("profile")
        .filter(pk=token[api_settings.USER_ID_CLAIM])
        .first()
    )
    if account is None or not account.is_active or account.profile.standing == BANNED:
        return AnonymousUser()
    if any(import_string(gate)("/ws/", account) for gate in settings.REQUEST_GATES):
        return AnonymousUser()
    return account


class CookieJWTAuthMiddleware:
    def __init__(self, inner):
        self.inner = inner

    async def __call__(self, scope, receive, send):
        raw_token = access_cookie_from(scope)
        user = AnonymousUser()
        if raw_token:
            user = await database_sync_to_async(account_for_token)(raw_token)
        scope = dict(scope, user=user)
        return await self.inner(scope, receive, send)
