from django.core.cache import cache
from django.db import transaction

from apps.core.audit import append_audit
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.core.hashing import salted_hash
from apps.privacy.models import MANDATORY_PURPOSES, AgeDeclaration, ConsentRecord, PrivacyNotice, Purpose
from apps.users.models import Profile, WorkArea
from apps.users.services.tokens import revoke_all_tokens

UNDER_AGE = "JobEz is only for adults (18 or over)."
CONSENT_CACHE_SECONDS = 300


def current_notice() -> PrivacyNotice | None:
    return PrivacyNotice.objects.filter(is_current=True).first()


def consent_cache_key(profile_id: int) -> str:
    return f"privacy:consent-ok:{profile_id}"


def latest_consents(profile: Profile) -> dict:
    latest = {}
    for record in ConsentRecord.objects.filter(profile=profile).order_by("purpose", "-at", "-pk"):
        latest.setdefault(record.purpose, record)
    return latest


def consent_complete(profile: Profile) -> bool:
    cached = cache.get(consent_cache_key(profile.pk))
    if cached is not None:
        return cached
    notice = current_notice()
    latest = latest_consents(profile)
    adult = AgeDeclaration.objects.filter(profile=profile, is_adult=True).exists()
    complete = (
        adult
        and notice is not None
        and all(
            purpose in latest and latest[purpose].granted and latest[purpose].notice_version == notice.version
            for purpose in MANDATORY_PURPOSES
        )
    )
    cache.set(consent_cache_key(profile.pk), complete, CONSENT_CACHE_SECONDS)
    return complete


def refuse_minor(profile: Profile, ip: str) -> None:
    with transaction.atomic():
        AgeDeclaration.objects.update_or_create(
            profile=profile, defaults={"is_adult": False, "ip_hash": salted_hash(ip)}
        )
        account = profile.account
        account.is_active = False
        account.save(update_fields=["is_active"])
        revoke_all_tokens(account)
        append_audit("privacy", account, "age.refused", profile, {})
    raise NotAllowed(UNDER_AGE)


def record_consent(
    profile: Profile, notice_version: str, age_confirmed: bool, purposes: list, ip: str
) -> dict:
    notice = current_notice()
    if notice is None or notice_version != notice.version:
        raise RuleBroken("Please read the latest privacy notice and try again.")
    if not age_confirmed:
        refuse_minor(profile, ip)
    missing = [purpose for purpose in MANDATORY_PURPOSES if purpose not in purposes]
    if missing:
        raise RuleBroken("The account and marketplace purposes are needed to use the service.")
    source = (
        ConsentRecord.Source.RENEWAL
        if ConsentRecord.objects.filter(profile=profile).exists()
        else ConsentRecord.Source.SIGN_UP
    )
    with transaction.atomic():
        AgeDeclaration.objects.update_or_create(
            profile=profile, defaults={"is_adult": True, "ip_hash": salted_hash(ip)}
        )
        ConsentRecord.objects.bulk_create(
            [
                ConsentRecord(
                    profile=profile,
                    purpose=purpose,
                    notice_version=notice.version,
                    granted=purpose in purposes,
                    ip_hash=salted_hash(ip),
                    source=source,
                )
                for purpose in Purpose.values
            ]
        )
        append_audit(
            "privacy",
            profile.account,
            "consent.recorded",
            profile,
            {"version": notice.version, "purposes": purposes},
        )
    cache.delete(consent_cache_key(profile.pk))
    return consent_state(profile)


def consent_state(profile: Profile) -> dict:
    latest = latest_consents(profile)
    return {purpose: bool(latest.get(purpose) and latest[purpose].granted) for purpose in Purpose.values}


def change_consents(profile: Profile, changes: dict, ip: str) -> dict:
    if any(purpose in MANDATORY_PURPOSES and not granted for purpose, granted in changes.items()):
        raise RuleBroken("Account and marketplace consent can only be withdrawn by deleting your account.")
    notice = current_notice()
    current = consent_state(profile)
    with transaction.atomic():
        for purpose, granted in changes.items():
            if current.get(purpose) == granted:
                continue
            ConsentRecord.objects.create(
                profile=profile,
                purpose=purpose,
                notice_version=notice.version if notice else "",
                granted=granted,
                ip_hash=salted_hash(ip),
                source=ConsentRecord.Source.SETTINGS,
            )
            append_audit(
                "privacy",
                profile.account,
                "consent.changed",
                profile,
                {"purpose": purpose, "granted": granted},
            )
        if changes.get(Purpose.LOCATION) is False:
            WorkArea.objects.filter(profile=profile).delete()
    cache.delete(consent_cache_key(profile.pk))
    return consent_state(profile)
