from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.cases.models import CaseSnapshot
from apps.cases.services.snapshot import replace_snapshot
from apps.chat.models import Message
from apps.core.audit import append_audit
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.market.models import ProfileSkill, SavedSearch
from apps.notifications.models import NotificationPreference
from apps.privacy.gates import erasure_pending_key
from apps.privacy.models import DataRequest, Nominee
from apps.privacy.services.holds import is_held
from apps.trust.models import DeviceSighting
from apps.users.models import Account, PortfolioItem, Profile, WorkArea
from apps.users.services.tokens import revoke_all_tokens
from apps.verification.models import Credential

DELETED_NAME = "Deleted user"
DELETED_MESSAGE = "[message deleted]"
REDACTED = "[redacted]"
PERSONAL_SNAPSHOT_KEYS = ("name", "email", "phone", "kyc_verified_name", "gstin")


def recently_signed_in(account: Account) -> bool:
    return bool(
        account.last_login
        and account.last_login >= timezone.now() - timedelta(minutes=settings.REAUTH_MINUTES)
    )


def require_fresh_sign_in(account: Account) -> None:
    if not recently_signed_in(account):
        raise NotAllowed("Sign in with Google again to confirm this request.")


def pending_erasure(profile: Profile) -> DataRequest | None:
    return DataRequest.objects.filter(
        profile=profile, kind=DataRequest.Kind.ERASURE, status=DataRequest.Status.RECEIVED
    ).first()


def deactivate(account: Account) -> None:
    Account.objects.filter(pk=account.pk).update(is_active=False)
    account.is_active = False
    revoke_all_tokens(account)


def request_erasure(profile: Profile, details: str) -> DataRequest:
    require_fresh_sign_in(profile.account)
    if pending_erasure(profile):
        raise RuleBroken("Your account is already scheduled for deletion.")
    now = timezone.now()
    with transaction.atomic():
        request = DataRequest.objects.create(
            profile=profile,
            kind=DataRequest.Kind.ERASURE,
            details=details,
            due_at=now + timedelta(days=settings.DATA_REQUEST_SLA_DAYS),
            grace_ends_at=now + timedelta(days=settings.ERASURE_GRACE_DAYS),
        )
        deactivate(profile.account)
        append_audit("privacy", profile.account, "erasure.requested", profile, {"request_id": request.pk})
    return request


def reopen_for_cancellation(account: Account) -> bool:
    request = pending_erasure(account.profile)
    if request is None or request.grace_ends_at <= timezone.now():
        return False
    Account.objects.filter(pk=account.pk).update(is_active=True)
    account.is_active = True
    seconds = int((request.grace_ends_at - timezone.now()).total_seconds())
    cache.set(erasure_pending_key(account.profile.pk), True, seconds)
    append_audit(
        "privacy", account, "erasure.reopened_for_cancel", account.profile, {"request_id": request.pk}
    )
    return True


def cancel_erasure(request: DataRequest, profile: Profile) -> DataRequest:
    if request.kind != DataRequest.Kind.ERASURE or request.status != DataRequest.Status.RECEIVED:
        raise RuleBroken("This request can no longer be cancelled.")
    require_fresh_sign_in(profile.account)
    request.status = DataRequest.Status.CANCELLED
    request.resolution = "Cancelled by the user during the grace period."
    request.save(update_fields=["status", "resolution", "updated_at"])
    Account.objects.filter(pk=profile.account_id).update(is_active=True)
    cache.delete(erasure_pending_key(profile.pk))
    append_audit("privacy", profile.account, "erasure.cancelled", profile, {"request_id": request.pk})
    return request


def anonymise_profile(profile: Profile) -> None:
    Profile.objects.filter(pk=profile.pk).update(
        first_name=DELETED_NAME,
        last_name="",
        bio="",
        company_name="",
        avatar_url="",
        phone="",
        phone_verified_at=None,
        gstin="",
        gstin_verified_at=None,
        kyc_verified_name="",
        kyc_provider_ref="",
    )
    Account.objects.filter(pk=profile.account_id).update(
        email=f"deleted+{profile.account_id}@invalid.local", is_active=False
    )
    for model in (
        WorkArea,
        PortfolioItem,
        ProfileSkill,
        SavedSearch,
        NotificationPreference,
        DeviceSighting,
        Nominee,
    ):
        model.objects.filter(profile=profile).delete()


def erase_documents(profile: Profile) -> None:
    for credential in Credential.objects.filter(profile=profile).exclude(document=""):
        credential.document.delete(save=False)
    Credential.objects.filter(profile=profile).update(
        document="", reference_contact="", link="", external_ref=""
    )


def erase_messages(profile: Profile) -> int:
    with_files = Message.objects.filter(sender=profile).exclude(attachment="")
    for message in with_files:
        message.attachment.delete(save=False)
    return Message.objects.filter(sender=profile).update(
        body=DELETED_MESSAGE, attachment="", attachment_name=""
    )


def redacted_data(data: dict, profile_id: int) -> dict:
    profiles = [
        {**item, **dict.fromkeys(PERSONAL_SNAPSHOT_KEYS, REDACTED)} if item.get("id") == profile_id else item
        for item in data.get("profiles", [])
    ]
    chat = [
        {**item, "body": DELETED_MESSAGE, "attachment": ""} if item.get("sender_id") == profile_id else item
        for item in data.get("chat", [])
    ]
    return {**data, "profiles": profiles, "chat": chat}


def redact_snapshots(profile: Profile) -> int:
    snapshots = CaseSnapshot.objects.select_related("case").filter(
        purged=False, data__profiles__contains=[{"id": profile.pk}]
    )
    for snapshot in snapshots:
        replace_snapshot(snapshot, redacted_data(snapshot.data, profile.pk), None, "erasure")
    return len(snapshots)


def run_erasure(request: DataRequest) -> DataRequest:
    profile = request.profile
    cache.delete(erasure_pending_key(profile.pk))
    with transaction.atomic():
        deactivate(profile.account)
        anonymise_profile(profile)
        if is_held(profile):
            request.status = DataRequest.Status.ON_HOLD
            request.resolution = (
                "Profile anonymised. Messages, documents and case records wait for a legal hold."
            )
        else:
            erase_documents(profile)
            erase_messages(profile)
            redact_snapshots(profile)
            request.status = DataRequest.Status.COMPLETED
            request.resolution = "Personal data erased. Financial records are kept as required by law."
        request.save(update_fields=["status", "resolution", "updated_at"])
        append_audit(
            "privacy",
            None,
            "erasure.processed",
            profile,
            {"request_id": request.pk, "status": request.status},
        )
    return request


def run_due_erasures() -> int:
    due = DataRequest.objects.select_related("profile__account").filter(
        kind=DataRequest.Kind.ERASURE, status=DataRequest.Status.RECEIVED, grace_ends_at__lte=timezone.now()
    )
    waiting = DataRequest.objects.select_related("profile__account").filter(
        kind=DataRequest.Kind.ERASURE, status=DataRequest.Status.ON_HOLD
    )
    processed = [run_erasure(request) for request in due]
    processed += [run_erasure(request) for request in waiting if not is_held(request.profile)]
    return len(processed)
