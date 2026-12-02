from celery import shared_task

from apps.cases.models import CaseEvidence
from apps.core.scanning import ScannerUnavailable, ScanStatus, scan_upload
from apps.users.models import Profile

SWEEP_LIMIT = 500


@shared_task(queue="default", autoretry_for=(ScannerUnavailable,), retry_backoff=60, max_retries=10)
def scan_case_evidence(evidence_id):
    item = (
        CaseEvidence.objects.filter(pk=evidence_id, scan_status=ScanStatus.PENDING).exclude(file="").first()
    )
    if item is None:
        return
    owner = Profile.objects.filter(account_id=item.submitted_by_id).first()
    status, name = scan_upload(item.file, owner)
    CaseEvidence.objects.filter(pk=item.pk).update(scan_status=status, file=name)


@shared_task(queue="default")
def scan_pending_case_evidence():
    pending = CaseEvidence.objects.filter(scan_status=ScanStatus.PENDING).exclude(file="")
    for evidence_id in pending.values_list("pk", flat=True)[:SWEEP_LIMIT]:
        scan_case_evidence.delay(evidence_id)
