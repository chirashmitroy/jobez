import re

from django.db import transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.core.providers import get_provider
from apps.core.signals import kyc_name_mismatch
from apps.users.models import Profile

MIN_NAME_OVERLAP = 0.5


def name_tokens(name: str) -> set:
    return {token for token in re.split(r"[^a-z]+", name.lower()) if token}


def names_match(profile_name: str, other_name: str) -> bool:
    mine = name_tokens(profile_name)
    theirs = name_tokens(other_name)
    if not mine or not theirs:
        return False
    return len(mine & theirs) / len(mine | theirs) >= MIN_NAME_OVERLAP


def start_kyc(profile: Profile) -> str:
    if profile.kyc_verified:
        raise RuleBroken("Your identity is already verified.")
    redirect_url = get_provider("KYC_PROVIDER_CLASS").start(profile)
    profile.kyc_status = Profile.KycStatus.PENDING
    profile.save(update_fields=["kyc_status", "updated_at"])
    return redirect_url


def complete_kyc(profile: Profile, code: str) -> Profile:
    if profile.kyc_status != Profile.KycStatus.PENDING:
        raise RuleBroken("Start identity verification first.")
    result = get_provider("KYC_PROVIDER_CLASS").complete(code)
    mismatch = result.status == "VERIFIED" and not names_match(profile.full_name, result.verified_name)
    verified = result.status == "VERIFIED" and not mismatch
    profile.kyc_status = Profile.KycStatus.VERIFIED if verified else Profile.KycStatus.FAILED
    profile.kyc_provider_ref = result.provider_ref[:100]
    profile.kyc_verified_name = result.verified_name[:160] if verified else ""
    profile.kyc_verified_at = timezone.now() if verified else None
    with transaction.atomic():
        profile.save()
        append_audit(
            "verification", profile.account, "kyc.completed", profile, {"status": profile.kyc_status}
        )
    if mismatch:
        transaction.on_commit(lambda: kyc_name_mismatch.send(sender=Profile, profile=profile))
    return profile


def verify_profile_gstin(profile: Profile, raw_gstin: str) -> Profile:
    gstin = raw_gstin.strip().upper()
    record = get_provider("GSTIN_PROVIDER_CLASS").lookup(gstin)
    if not record.active:
        raise RuleBroken("This GSTIN is not active.")
    profile.gstin = gstin
    profile.gstin_verified_at = timezone.now()
    with transaction.atomic():
        profile.save(update_fields=["gstin", "gstin_verified_at", "updated_at"])
        append_audit("verification", profile.account, "gstin.verified", profile, {"gstin": gstin})
    return profile
