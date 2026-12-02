from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.core.exceptions import SignInFailed
from apps.core.jwt import FmcRefreshToken
from apps.users.models import Account

SIGN_IN_AGAIN = "Sign in again."


def issue_tokens(account: Account) -> FmcRefreshToken:
    return FmcRefreshToken.for_user(account)


def rotate_refresh_token(raw_refresh: str) -> FmcRefreshToken:
    try:
        old = FmcRefreshToken(raw_refresh)
    except TokenError as error:
        raise SignInFailed(SIGN_IN_AGAIN) from error
    account = Account.objects.filter(pk=old[api_settings.USER_ID_CLAIM], is_active=True).first()
    if account is None:
        raise SignInFailed(SIGN_IN_AGAIN)
    old.blacklist()
    return FmcRefreshToken.for_user(account)


def revoke_refresh_token(raw_refresh: str) -> None:
    try:
        FmcRefreshToken(raw_refresh).blacklist()
    except TokenError:
        return


def revoke_all_tokens(account: Account) -> int:
    outstanding = OutstandingToken.objects.filter(user=account, blacklistedtoken__isnull=True)
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=token) for token in outstanding], ignore_conflicts=True
    )
    return len(outstanding)
