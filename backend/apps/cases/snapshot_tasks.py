from celery import shared_task

from apps.cases.services.snapshot import take_snapshot


@shared_task(queue="trust")
def take_snapshot_task(case_id):
    take_snapshot(case_id)
