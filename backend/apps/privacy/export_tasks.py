from celery import shared_task

from apps.privacy.export import build_export
from apps.privacy.models import DataRequest


@shared_task(queue="default")
def build_export_task(request_id):
    request = DataRequest.objects.select_related("profile__account").filter(pk=request_id).first()
    if request is not None and not request.result_file:
        build_export(request)
