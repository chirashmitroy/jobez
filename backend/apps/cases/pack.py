import csv
import hashlib
import hmac
import io
import json
import zipfile
from pathlib import PurePath

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.serializers.json import DjangoJSONEncoder
from django.template.loader import render_to_string
from django.utils import timezone
from weasyprint import HTML

from apps.cases.models import Case, CaseEvidence, CybercellReferral
from apps.cases.selectors.timeline import build_timeline
from apps.cases.services.events import record_event
from apps.core.models import AuditChainHead
from apps.core.scanning import ScanStatus

MANIFEST = "manifest.json"
SIGNATURE = "manifest.sig"
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sha256_of(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def sign_manifest(manifest: bytes) -> str:
    return hmac.new(settings.EVIDENCE_SIGNING_KEY.encode(), manifest, hashlib.sha256).hexdigest()


def safe_cell(value) -> str:
    text = str(value)
    return f"'{text}" if text.startswith(FORMULA_PREFIXES) else text


def timeline_csv(items: list) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["time", "actor", "source", "description", "link", "after_snapshot"])
    for item in items:
        row = [item.local_time, item.actor, item.source, item.description, item.link, item.after_snapshot]
        writer.writerow([safe_cell(value) for value in row])
    return buffer.getvalue().encode()


def pdf(template: str, context: dict) -> bytes:
    return HTML(string=render_to_string(template, context)).write_pdf()


def evidence_files(case: Case) -> dict:
    files = {}
    for item in (
        CaseEvidence.objects.filter(case=case, scan_status=ScanStatus.CLEAN).exclude(file="").order_by("pk")
    ):
        with item.file.open("rb") as handle:
            files[f"evidence/{item.pk}{PurePath(item.file.name).suffix.lower()}"] = handle.read()
    return files


def pack_files(case: Case) -> tuple[dict, object]:
    snapshot = case.snapshots.filter(purged=False).order_by("-taken_at").first()
    snapshot_data = snapshot.data if snapshot else {}
    timeline = build_timeline(case, {"from_creation": True})
    context = {"case": case, "timeline": timeline, "snapshot": snapshot_data, "generated_at": timezone.now()}
    files = {
        "case_summary.pdf": pdf("cases/pack_summary.html", context),
        "timeline.csv": timeline_csv(timeline),
        "snapshot.json": json.dumps(snapshot_data, cls=DjangoJSONEncoder, indent=2, sort_keys=True).encode(),
        "chat_transcript.pdf": pdf(
            "cases/pack_chat.html", {**context, "messages": snapshot_data.get("chat", [])}
        ),
    }
    files.update(evidence_files(case))
    return files, snapshot


def manifest_for(case: Case, files: dict, snapshot, staff) -> bytes:
    head = AuditChainHead.objects.filter(stream=f"case:{case.pk}").first()
    manifest = {
        "case": case.number,
        "files": {name: sha256_of(content) for name, content in sorted(files.items())},
        "snapshot_sha256": snapshot.sha256 if snapshot else "",
        "audit_head_hash": head.last_hash if head else "",
        "generated_at": timezone.now().isoformat(),
        "generated_by": staff.pk if staff else None,
    }
    return json.dumps(manifest, indent=2, sort_keys=True).encode()


def zip_bytes(files: dict) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def build_evidence_pack(referral: CybercellReferral, staff) -> CybercellReferral:
    case = referral.case
    files, snapshot = pack_files(case)
    manifest = manifest_for(case, files, snapshot, staff)
    archive = zip_bytes({**files, MANIFEST: manifest, SIGNATURE: sign_manifest(manifest).encode()})
    referral.pack.save(f"{case.number}.zip", ContentFile(archive), save=False)
    referral.pack_sha256 = sha256_of(archive)
    referral.save(update_fields=["pack", "pack_sha256", "updated_at"])
    record_event(
        case, "EVIDENCE_PACK_BUILT", staff, {"referral_id": referral.pk, "sha256": referral.pack_sha256}
    )
    return referral


def verify_evidence_pack(archive) -> list:
    try:
        with zipfile.ZipFile(archive) as opened:
            contents = {name: opened.read(name) for name in opened.namelist()}
    except (zipfile.BadZipFile, OSError):
        return ["The file is not a readable evidence pack."]
    if MANIFEST not in contents or SIGNATURE not in contents:
        return ["The manifest or its signature is missing."]
    manifest = contents.pop(MANIFEST)
    problems = []
    if not hmac.compare_digest(sign_manifest(manifest), contents.pop(SIGNATURE).decode(errors="replace")):
        problems.append("The manifest signature does not match.")
    expected = json.loads(manifest)["files"]
    for name, digest in expected.items():
        if name not in contents:
            problems.append(f"Missing file: {name}")
        elif sha256_of(contents[name]) != digest:
            problems.append(f"Hash mismatch: {name}")
    problems += [f"Unexpected file: {name}" for name in sorted(set(contents) - set(expected))]
    return problems
