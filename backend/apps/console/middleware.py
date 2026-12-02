import time

from django.conf import settings
from django.contrib.auth import logout
from django.shortcuts import redirect
from django.urls import reverse

from apps.cases.services.cybercell import active_officer
from apps.console.roles import CYBERCELL
from apps.core.network import client_ip

STARTED = "console_started_at"
LAST_SEEN = "console_last_seen_at"


def console_path(path: str) -> bool:
    return path.startswith(f"/{settings.ADMIN_URL}")


def session_expired(session, now: float) -> bool:
    started = session.get(STARTED, now)
    last_seen = session.get(LAST_SEEN, now)
    return (
        now - last_seen > settings.CONSOLE_IDLE_SECONDS or now - started > settings.CONSOLE_ABSOLUTE_SECONDS
    )


def officer_blocked(request) -> bool:
    user = request.user
    if not user.groups.filter(name=CYBERCELL).exists():
        return False
    return active_officer(user, client_ip(request)) is None


class ConsoleSessionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated or not console_path(request.path):
            return self.get_response(request)
        now = time.time()
        if session_expired(request.session, now) or officer_blocked(request):
            logout(request)
            return redirect(reverse("admin:login"))
        request.session.setdefault(STARTED, now)
        request.session[LAST_SEEN] = now
        return self.get_response(request)
