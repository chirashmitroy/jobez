from celery import shared_task

from apps.privacy import retention
from apps.privacy.services import erasure, holds, requests


@shared_task(queue="default")
def release_expired_legal_holds():
    released = holds.release_expired_holds()
    return {"released": len(released), "erasures": erasure.run_due_erasures()}


@shared_task(queue="default")
def run_due_erasures():
    return erasure.run_due_erasures()


@shared_task(queue="default")
def apply_retention_task():
    return [run.affected for run in retention.apply_retention()]


@shared_task(queue="default")
def purge_export_files():
    return requests.purge_export_files()
