from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


class RuleBroken(Exception):
    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class NotAllowed(RuleBroken):
    status_code = status.HTTP_403_FORBIDDEN


class LimitReached(RuleBroken):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS


class SignInFailed(RuleBroken):
    status_code = status.HTTP_401_UNAUTHORIZED


def api_exception_handler(exc, context):
    if isinstance(exc, RuleBroken):
        return Response({"detail": exc.message}, status=exc.status_code)
    return exception_handler(exc, context)
