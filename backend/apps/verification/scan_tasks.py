from celery import shared_task

from apps.core.scanning import ScannerUnavailable, ScanStatus, scan_upload
from apps.verification.models import CaseEvidence, Credential

SWEEP_LIMIT = 500


@shared_task(queue="default", autoretry_for=(ScannerUnavailable,), retry_backoff=60, max_retries=10)
def scan_credential_document(credential_id):
    credential = Credential.objects.select_related("profile").filter(
        pk=credential_id, scan_status=ScanStatus.PENDING
    )
    credential = credential.exclude(document="").first()
    if credential is None:
        return
    status, name = scan_upload(credential.document, credential.profile)
    Credential.objects.filter(pk=credential.pk).update(scan_status=status, document=name)


@shared_task(queue="default", autoretry_for=(ScannerUnavailable,), retry_backoff=60, max_retries=10)
def scan_verification_evidence(evidence_id):
    item = (
        CaseEvidence.objects.filter(pk=evidence_id, scan_status=ScanStatus.PENDING).exclude(file="").first()
    )
    if item is None:
        return
    status, name = scan_upload(item.file)
    CaseEvidence.objects.filter(pk=item.pk).update(scan_status=status, file=name)


@shared_task(queue="default")
def scan_pending_documents():
    credentials = Credential.objects.filter(scan_status=ScanStatus.PENDING).exclude(document="")
    for credential_id in credentials.values_list("pk", flat=True)[:SWEEP_LIMIT]:
        scan_credential_document.delay(credential_id)
    evidence = CaseEvidence.objects.filter(scan_status=ScanStatus.PENDING).exclude(file="")
    for evidence_id in evidence.values_list("pk", flat=True)[:SWEEP_LIMIT]:
        scan_verification_evidence.delay(evidence_id)
