from django.db import transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.core.scanning import ScanStatus
from apps.core.signals import credential_verified
from apps.notifications.services import notify
from apps.users.models import Profile
from apps.verification.models import Credential
from apps.verification.scan_tasks import scan_credential_document
from apps.verification.services.skills import refresh_skill_flags

CREDENTIAL_FIELDS = ("kind", "title", "issuer", "year", "reference_contact", "link")


def announce_credential_change(profile: Profile) -> None:
    transaction.on_commit(lambda: credential_verified.send(sender=Credential, profile=profile))


def save_credential(profile: Profile, data: dict, credential: Credential | None = None) -> Credential:
    if credential is not None and credential.verified_at and not credential.revoked_at:
        raise RuleBroken("Verified credentials cannot be edited.")
    credential = credential or Credential(profile=profile)
    for field in CREDENTIAL_FIELDS:
        if field in data:
            setattr(credential, field, data[field])
    if data.get("document"):
        credential.document = data["document"]
        credential.scan_status = ScanStatus.PENDING
    if credential.level != Credential.Level.CONFIRMED:
        credential.level = Credential.Level.DOCUMENT if credential.document else Credential.Level.SELF
    with transaction.atomic():
        credential.save()
        if "skills" in data:
            credential.skills.set(data["skills"])
        refresh_skill_flags(profile)
        if data.get("document"):
            transaction.on_commit(lambda: scan_credential_document.delay(credential.pk))
    return credential


def mark_confirmed(credential: Credential, badge: str, actor, case=None) -> Credential:
    credential.level = Credential.Level.CONFIRMED
    credential.badge = badge
    credential.verified_at = timezone.now()
    credential.revoked_at = None
    credential.save(update_fields=["level", "badge", "verified_at", "revoked_at", "updated_at"])
    refresh_skill_flags(credential.profile)
    append_audit(
        "verification",
        actor,
        "credential.verified",
        credential,
        {"badge": badge, "case_id": case.pk if case else None},
    )
    notify(credential.profile, "verification.credential_verified", {"credential": credential.title})
    announce_credential_change(credential.profile)
    return credential


def revoke_credential(credential: Credential, staff, reason: str) -> Credential:
    with transaction.atomic():
        credential.revoked_at = timezone.now()
        credential.level = Credential.Level.SELF
        credential.badge = Credential.Badge.NONE
        credential.save(update_fields=["revoked_at", "level", "badge", "updated_at"])
        refresh_skill_flags(credential.profile)
        append_audit("verification", staff, "credential.revoked", credential, {"reason": reason})
        announce_credential_change(credential.profile)
    return credential
