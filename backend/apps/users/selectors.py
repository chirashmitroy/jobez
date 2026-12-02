from django.conf import settings
from django.utils.module_loading import import_string

from apps.users.models import Locality, Profile


def own_session_status(profile: Profile) -> dict:
    return {"phone_verified": profile.phone_verified, "kyc_status": profile.kyc_status}


def session_status(profile: Profile) -> dict:
    status = {}
    for source_path in settings.SESSION_STATUS_SOURCES:
        status.update(import_string(source_path)(profile))
    return status


def search_localities(search: str):
    localities = Locality.objects.order_by("city", "name")
    if search:
        localities = localities.filter(name__icontains=search[:100])
    return localities


def phone_taken_by_other(phone: str, profile: Profile) -> bool:
    return (
        Profile.objects.filter(phone=phone, phone_verified_at__isnull=False).exclude(pk=profile.pk).exists()
    )
