from celery import shared_task
from django.db import transaction

from apps.workez_bridge.services.events import announce_expiries, deliver_event, stale_event_ids


def send_soon(events):
    for event in events:
        if event is not None:
            transaction.on_commit(lambda pk=event.pk: deliver_event_task.delay(pk))


@shared_task(queue="default")
def deliver_event_task(event_id):
    retry_in = deliver_event(event_id)
    if retry_in:
        deliver_event_task.apply_async((event_id,), countdown=retry_in)
    return retry_in


@shared_task(queue="default")
def announce_expiries_task():
    events = announce_expiries()
    send_soon(events)
    return len(events)


@shared_task(queue="default")
def redeliver_events_task():
    event_ids = stale_event_ids()
    for event_id in event_ids:
        deliver_event_task.delay(event_id)
    return len(event_ids)
