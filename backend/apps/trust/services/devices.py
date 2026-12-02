from datetime import timedelta

from django.db.models import Count
from django.utils import timezone

from apps.trust.models import DeviceSighting, Flag
from apps.trust.services.ramp import open_flag
from apps.users.models import Profile

SHARED_THRESHOLD = 3
LOOKBACK_DAYS = 30


def record_sighting(profile: Profile, device_hash: str, ip_hash: str) -> None:
    if not device_hash:
        return
    DeviceSighting.objects.update_or_create(
        profile=profile, device_hash=device_hash, defaults={"ip_hash": ip_hash, "last_seen": timezone.now()}
    )


def shared_values(queryset, field: str):
    return (
        queryset.values(field)
        .annotate(profiles=Count("profile", distinct=True))
        .filter(profiles__gte=SHARED_THRESHOLD)
        .values_list(field, flat=True)
    )


def flag_shared(kind: str, value: str, profile_ids: list) -> None:
    profiles = Profile.objects.filter(pk__in=profile_ids).order_by("pk")
    first = profiles.first()
    if first is not None:
        open_flag(first, kind, {"profile_ids": sorted(profile_ids)}, f"{kind.lower()}:{value[:100]}")


def detect_shared_devices() -> int:
    since = timezone.now() - timedelta(days=LOOKBACK_DAYS)
    recent = DeviceSighting.objects.filter(last_seen__gte=since)
    flagged = 0
    for device_hash in shared_values(recent, "device_hash"):
        ids = list(recent.filter(device_hash=device_hash).values_list("profile_id", flat=True).distinct())
        flag_shared(Flag.Kind.SHARED_DEVICE, device_hash, ids)
        flagged += 1
    return flagged


def detect_shared_payments(payment_querysets) -> int:
    flagged = 0
    for queryset in payment_querysets:
        with_fingerprint = queryset.exclude(payment_fingerprint="")
        for fingerprint in shared_values(with_fingerprint, "payment_fingerprint"):
            ids = list(
                with_fingerprint.filter(payment_fingerprint=fingerprint)
                .values_list("profile_id", flat=True)
                .distinct()
            )
            flag_shared(Flag.Kind.SHARED_PAYMENT, fingerprint, ids)
            flagged += 1
    return flagged
