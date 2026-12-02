import hashlib
import hmac
import secrets

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import LimitReached, RuleBroken
from apps.core.signals import phone_otp_requested
from apps.users.models import Profile
from apps.users.selectors import phone_taken_by_other

OTP_SECONDS = 300
RESEND_SECONDS = 60
MAX_SENDS_PER_DAY = 5
MAX_ATTEMPTS = 5
DAY_SECONDS = 86400 * 2
PHONE_TAKEN = "This phone number is already verified on another account."


def otp_hash(otp: str, phone: str) -> str:
    return hashlib.sha256(f"{otp}{phone}{settings.SECRET_KEY}".encode()).hexdigest()


def otp_key(profile: Profile, phone: str) -> str:
    return f"otp:{profile.pk}:{phone}"


def daily_send_key(phone: str) -> str:
    return f"otp_daily:{phone}:{timezone.localdate():%Y%m%d}"


def count_daily_send(phone: str) -> int:
    key = daily_send_key(phone)
    cache.add(key, 0, DAY_SECONDS)
    return cache.incr(key)


def send_phone_otp(profile: Profile, phone: str) -> None:
    if phone_taken_by_other(phone, profile):
        raise RuleBroken(PHONE_TAKEN)
    if not cache.add(f"otp_resend:{phone}", 1, RESEND_SECONDS):
        raise LimitReached("Please wait a minute before asking for a new code.")
    if count_daily_send(phone) > MAX_SENDS_PER_DAY:
        raise LimitReached("Too many codes sent to this number today.")
    otp = f"{secrets.randbelow(1_000_000):06d}"
    cache.set(otp_key(profile, phone), {"hash": otp_hash(otp, phone), "attempts": 0}, OTP_SECONDS)
    phone_otp_requested.send(sender=Profile, profile=profile, phone=phone, otp=otp)


def check_phone_otp(profile: Profile, phone: str, otp: str) -> None:
    key = otp_key(profile, phone)
    stored = cache.get(key)
    if stored is None:
        raise RuleBroken("Code expired. Ask for a new one.")
    if stored["attempts"] >= MAX_ATTEMPTS:
        cache.delete(key)
        raise RuleBroken("Too many wrong attempts. Ask for a new code.")
    if not hmac.compare_digest(stored["hash"], otp_hash(otp, phone)):
        stored["attempts"] += 1
        cache.set(key, stored, OTP_SECONDS)
        raise RuleBroken("Wrong code.")
    cache.delete(key)


def verify_phone(profile: Profile, phone: str, otp: str) -> Profile:
    check_phone_otp(profile, phone, otp)
    profile.phone = phone
    profile.phone_verified_at = timezone.now()
    try:
        with transaction.atomic():
            profile.save(update_fields=["phone", "phone_verified_at", "updated_at"])
            append_audit(
                "verification", profile.account, "phone.verified", profile, {"phone_last4": phone[-4:]}
            )
    except IntegrityError as error:
        raise RuleBroken(PHONE_TAKEN) from error
    return profile
