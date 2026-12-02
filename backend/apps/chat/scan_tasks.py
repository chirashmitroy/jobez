from celery import shared_task

from apps.chat.models import Message
from apps.core.scanning import ScannerUnavailable, ScanStatus, scan_upload

SWEEP_LIMIT = 500


@shared_task(queue="default", autoretry_for=(ScannerUnavailable,), retry_backoff=60, max_retries=10)
def scan_message_attachment(message_id):
    message = Message.objects.select_related("sender").filter(pk=message_id, scan_status=ScanStatus.PENDING)
    message = message.exclude(attachment="").first()
    if message is None:
        return
    status, name = scan_upload(message.attachment, message.sender)
    Message.objects.filter(pk=message.pk).update(scan_status=status, attachment=name)


@shared_task(queue="default")
def scan_pending_attachments():
    pending = Message.objects.filter(scan_status=ScanStatus.PENDING).exclude(attachment="")
    for message_id in pending.values_list("pk", flat=True)[:SWEEP_LIMIT]:
        scan_message_attachment.delay(message_id)
