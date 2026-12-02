from celery import shared_task

from apps.billing.services import lifecycle, payments


@shared_task(queue="default")
def reconcile_pending_payments_task():
    return payments.reconcile_pending_payments()


@shared_task(queue="default")
def expire_abandoned_checkouts_task():
    return lifecycle.expire_abandoned_checkouts()


@shared_task(queue="default")
def renewal_reminders_task():
    return lifecycle.send_renewal_reminders()


@shared_task(queue="trust")
def cancel_banned_subscriptions(profile_id):
    return lifecycle.cancel_for_ban(profile_id)
