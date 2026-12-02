from django.core.cache import cache

from apps.privacy.services.consent import consent_complete

ALWAYS_OPEN = ("/api/auth/consent/", "/api/auth/logout/", "/api/privacy/info/")
CONSENT_NEEDED = "Accept the privacy notice to continue."
DELETION_PENDING = "Your account is scheduled for deletion. Cancel the deletion request to continue."


def erasure_pending_key(profile_id: int) -> str:
    return f"privacy:erasure-pending:{profile_id}"


def privacy_gate(path: str, account) -> str | None:
    profile = getattr(account, "profile", None)
    if profile is None or path in ALWAYS_OPEN:
        return None
    if cache.get(erasure_pending_key(profile.pk)):
        is_cancel = path.startswith("/api/privacy/requests/") and path.endswith("/cancel/")
        return None if is_cancel else DELETION_PENDING
    if not consent_complete(profile):
        return CONSENT_NEEDED
    return None
