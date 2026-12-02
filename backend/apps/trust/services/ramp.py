import time

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.exceptions import LimitReached, NotAllowed
from apps.trust.models import Flag
from apps.trust.selectors import ramp_limit, trust_tier
from apps.trust.services.risk import hold_new_content
from apps.users.models import Profile

RAMP_KEY_SECONDS = 2 * 86400
LIMIT_MESSAGE = "Daily limit reached. Limits grow as you complete projects."
WINDOW_SECONDS = 300
MAX_APPLICATIONS_PER_WINDOW = 10
MAX_CONVERSATIONS_PER_WINDOW = 20


def ensure_not_restricted(profile: Profile) -> None:
    if profile.standing == Profile.Standing.RESTRICTED:
        until = profile.restricted_until
        when = f" until {timezone.localtime(until):%d %b %Y}" if until else ""
        raise NotAllowed(f"Your account is restricted{when}.")


def check_and_count(profile: Profile, action: str) -> int:
    key = f"ramp:{profile.pk}:{action}:{timezone.localdate():%Y%m%d}"
    cache.add(key, 0, RAMP_KEY_SECONDS)
    used = cache.incr(key)
    if used > ramp_limit(trust_tier(profile), action):
        raise LimitReached(LIMIT_MESSAGE)
    return used


def window_bucket() -> int:
    return int(time.time() // WINDOW_SECONDS)


def counted(key: str) -> int:
    cache.add(key, 0, WINDOW_SECONDS * 2)
    return cache.incr(key)


def open_flag(profile: Profile, kind: str, details: dict, dedupe_key: str = "") -> Flag | None:
    try:
        with transaction.atomic():
            return Flag.objects.create(profile=profile, kind=kind, details=details, dedupe_key=dedupe_key)
    except IntegrityError:
        return None


def flag_velocity(profile: Profile, details: dict) -> None:
    if hold_new_content(profile.pk):
        open_flag(profile, Flag.Kind.VELOCITY, details, f"velocity:{profile.pk}:{window_bucket()}")


def record_application_velocity(profile: Profile) -> None:
    count = counted(f"vel:apply:{profile.pk}:{window_bucket()}")
    if count > MAX_APPLICATIONS_PER_WINDOW:
        flag_velocity(profile, {"applications_in_5_minutes": count})


def record_message_velocity(profile: Profile, conversation_id: int) -> None:
    bucket = window_bucket()
    if not cache.add(f"vel:conv:{profile.pk}:{bucket}:{conversation_id}", 1, WINDOW_SECONDS * 2):
        return
    count = counted(f"vel:convs:{profile.pk}:{bucket}")
    if count > MAX_CONVERSATIONS_PER_WINDOW:
        flag_velocity(profile, {"conversations_in_5_minutes": count})
