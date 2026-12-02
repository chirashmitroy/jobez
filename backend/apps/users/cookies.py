from django.conf import settings

from apps.core.authentication import ACCESS_COOKIE, REFRESH_COOKIE
from apps.core.jwt import FmcRefreshToken

REFRESH_COOKIE_PATH = "/api/auth/"


def cookie_options(domain):
    return {
        "httponly": True,
        "secure": settings.COOKIE_SECURE,
        "samesite": settings.COOKIE_SAMESITE,
        "domain": domain or None,
    }


def set_token_cookies(response, refresh: FmcRefreshToken) -> None:
    lifetimes = settings.SIMPLE_JWT
    response.set_cookie(
        ACCESS_COOKIE,
        str(refresh.access_token),
        max_age=int(lifetimes["ACCESS_TOKEN_LIFETIME"].total_seconds()),
        path="/",
        **cookie_options(settings.PARENT_COOKIE_DOMAIN),
    )
    response.set_cookie(
        REFRESH_COOKIE,
        str(refresh),
        max_age=int(lifetimes["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        path=REFRESH_COOKIE_PATH,
        **cookie_options(settings.COOKIE_DOMAIN),
    )


def clear_token_cookies(response) -> None:
    response.delete_cookie(
        ACCESS_COOKIE,
        path="/",
        domain=settings.PARENT_COOKIE_DOMAIN or None,
        samesite=settings.COOKIE_SAMESITE,
    )
    response.delete_cookie(
        REFRESH_COOKIE,
        path=REFRESH_COOKIE_PATH,
        domain=settings.COOKIE_DOMAIN or None,
        samesite=settings.COOKIE_SAMESITE,
    )
