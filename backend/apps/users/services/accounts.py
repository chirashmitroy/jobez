from django.db import transaction
from django.utils import timezone

from apps.core.hashing import salted_hash
from apps.core.signals import profile_signed_in
from apps.users.models import Account, Profile

PROFILE_FIELDS = ("first_name", "last_name", "bio", "company_name", "work_mode")


def account_for_google_claims(claims: dict) -> Account:
    email = claims["email"].strip().lower()
    account = Account.objects.select_related("profile").filter(email=email).first()
    if account is not None:
        return account
    with transaction.atomic():
        account = Account.objects.create_user(email=email)
        profile = account.profile
        profile.first_name = (claims.get("given_name") or "")[:80]
        profile.last_name = (claims.get("family_name") or "")[:80]
        profile.avatar_url = (claims.get("picture") or "")[:500]
        profile.save(update_fields=["first_name", "last_name", "avatar_url", "updated_at"])
    return account


def record_sign_in(profile: Profile, device_id: str, ip_address: str) -> None:
    device_hash = salted_hash(device_id) if device_id else ""
    ip_hash = salted_hash(ip_address) if ip_address else ""
    Account.objects.filter(pk=profile.account_id).update(last_login=timezone.now())

    def send():
        profile_signed_in.send(sender=Profile, profile=profile, device_hash=device_hash, ip_hash=ip_hash)

    transaction.on_commit(send)


def update_profile(profile: Profile, changes: dict) -> Profile:
    for field in PROFILE_FIELDS:
        if field in changes:
            setattr(profile, field, changes[field])
    profile.save()
    return profile
