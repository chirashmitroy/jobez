from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.notifications.services import notify
from apps.privacy.export_tasks import build_export_task
from apps.privacy.models import DataRequest, Nominee
from apps.privacy.services.erasure import request_erasure, require_fresh_sign_in
from apps.users.models import Profile

SELF_SERVICE_KINDS = (DataRequest.Kind.ACCESS, DataRequest.Kind.CORRECTION, DataRequest.Kind.GRIEVANCE)


def sla_days(kind: str) -> int:
    return (
        settings.GRIEVANCE_SLA_DAYS if kind == DataRequest.Kind.GRIEVANCE else settings.DATA_REQUEST_SLA_DAYS
    )


def check_export_interval(profile: Profile) -> None:
    since = timezone.now() - timedelta(days=settings.EXPORT_INTERVAL_DAYS)
    recent = DataRequest.objects.filter(profile=profile, kind=DataRequest.Kind.ACCESS, created_at__gte=since)
    if recent.exclude(status=DataRequest.Status.REJECTED).exists():
        raise RuleBroken(f"You can download your data once every {settings.EXPORT_INTERVAL_DAYS} days.")


def create_request(profile: Profile, kind: str, details: str) -> DataRequest:
    if kind == DataRequest.Kind.ERASURE:
        return request_erasure(profile, details)
    if kind not in SELF_SERVICE_KINDS:
        raise RuleBroken("This request type is not available here.")
    if kind == DataRequest.Kind.ACCESS:
        check_export_interval(profile)
    with transaction.atomic():
        request = DataRequest.objects.create(
            profile=profile,
            kind=kind,
            details=details,
            due_at=timezone.now() + timedelta(days=sla_days(kind)),
        )
        append_audit(
            "privacy", profile.account, f"request.{kind.lower()}", profile, {"request_id": request.pk}
        )
        if kind == DataRequest.Kind.ACCESS:
            transaction.on_commit(lambda: build_export_task.delay(request.pk))
    return request


def export_for_download(request: DataRequest, profile: Profile) -> DataRequest:
    if request.kind != DataRequest.Kind.ACCESS or not request.result_file:
        raise RuleBroken("This export is not ready.")
    if request.result_expires_at is None or request.result_expires_at <= timezone.now():
        raise RuleBroken("This download link has expired. Request a new export.")
    require_fresh_sign_in(profile.account)
    append_audit("privacy", profile.account, "export.downloaded", profile, {"request_id": request.pk})
    return request


def purge_export_files() -> int:
    expired = DataRequest.objects.filter(result_expires_at__lte=timezone.now()).exclude(result_file="")
    count = 0
    for request in expired:
        request.result_file.delete(save=False)
        DataRequest.objects.filter(pk=request.pk).update(result_file="")
        count += 1
    return count


def save_nominee(profile: Profile, data: dict) -> Nominee:
    nominee, _ = Nominee.objects.update_or_create(profile=profile, defaults=data)
    append_audit("privacy", profile.account, "nominee.saved", profile, {"relation": data["relation"]})
    return nominee


def record_law_enforcement(staff, agency: str, legal_basis: str, shared: str, profile: Profile | None = None):
    details = f"Agency: {agency}\nLegal basis: {legal_basis}\nShared: {shared}"
    request = DataRequest.objects.create(
        profile=profile,
        kind=DataRequest.Kind.LAW_ENFORCEMENT,
        details=details,
        handled_by=staff,
        status=DataRequest.Status.COMPLETED,
        due_at=timezone.now(),
        resolution=f"Shared on {timezone.localdate()}",
    )
    append_audit("privacy", staff, "law_enforcement.recorded", request, {"agency": agency})
    return request


def resolve_request(request: DataRequest, staff, status: str, resolution: str) -> DataRequest:
    request.status = status
    request.resolution = resolution
    request.handled_by = staff
    request.save(update_fields=["status", "resolution", "handled_by", "updated_at"])
    append_audit("privacy", staff, "request.resolved", request, {"status": status})
    if request.profile_id:
        notify(
            request.profile,
            "privacy.request_update",
            {"kind": request.get_kind_display(), "status": status},
            {"request_id": request.pk},
        )
    return request
