import io
import json
import zipfile
from datetime import timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.serializers.json import DjangoJSONEncoder
from django.template.loader import render_to_string
from django.utils import timezone

from apps.core.audit import append_audit
from apps.notifications.services import notify
from apps.privacy.models import DataRequest
from apps.privacy.registry import REGISTRY
from apps.users.models import Profile


def export_data(profile: Profile) -> dict:
    return {entry["category"]: entry["export"](profile) for entry in REGISTRY}


def export_archive(profile: Profile) -> bytes:
    data = export_data(profile)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for category, content in data.items():
            archive.writestr(f"{category}.json", json.dumps(content, cls=DjangoJSONEncoder, indent=2))
        archive.writestr(
            "summary.html",
            render_to_string("privacy/export_summary.html", {"data": data, "registry": REGISTRY}),
        )
    return buffer.getvalue()


def build_export(request: DataRequest) -> DataRequest:
    request.result_file.save(
        f"export-{request.pk}.zip", ContentFile(export_archive(request.profile)), save=False
    )
    request.result_expires_at = timezone.now() + timedelta(days=settings.EXPORT_LINK_DAYS)
    request.status = DataRequest.Status.COMPLETED
    request.save(update_fields=["result_file", "result_expires_at", "status", "updated_at"])
    append_audit("privacy", None, "export.built", request.profile, {"request_id": request.pk})
    notify(request.profile, "privacy.export_ready", {}, {"request_id": request.pk})
    return request
