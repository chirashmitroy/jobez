from django.utils import timezone

from apps.privacy.models import DataRequest, PrivacyNotice, Purpose
from apps.privacy.services.consent import record_consent
from apps.privacy.services.erasure import run_erasure
from apps.privacy.services.requests import create_request
from apps.users.models import Account, Profile

DEMO_PURPOSES = [Purpose.ACCOUNT, Purpose.MARKETPLACE, Purpose.LOCATION, Purpose.VERIFICATION]


def consent_everyone(domain: str) -> int:
    notice = PrivacyNotice.objects.get(is_current=True)
    profiles = Profile.objects.filter(account__email__endswith=f"@{domain}")
    for profile in profiles:
        record_consent(profile, notice.version, True, DEMO_PURPOSES, "127.0.0.1")
    return len(profiles)


def fresh_sign_in(profile: Profile) -> None:
    Account.objects.filter(pk=profile.account_id).update(last_login=timezone.now())
    profile.account.refresh_from_db()


def privacy_journeys(people: dict) -> dict:
    export = create_request(people["varun"], DataRequest.Kind.ACCESS, "")
    fresh_sign_in(people["farhan"])
    in_grace = create_request(people["farhan"], DataRequest.Kind.ERASURE, "Please delete my account.")
    held_profile = people["imran"]
    fresh_sign_in(held_profile)
    held = create_request(held_profile, DataRequest.Kind.ERASURE, "Delete everything about me.")
    DataRequest.objects.filter(pk=held.pk).update(grace_ends_at=timezone.now())
    held.refresh_from_db()
    run_erasure(held)
    export.refresh_from_db()
    return {"export": export, "in_grace": in_grace, "on_hold": held}
