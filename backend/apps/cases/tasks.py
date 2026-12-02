from celery import shared_task

from apps.cases.services import cybercell, flow, payouts


@shared_task(queue="default")
def case_sla_watch():
    return flow.watch_deadlines() + flow.close_expired_decisions()


@shared_task(queue="default")
def send_waiting_payouts():
    return payouts.release_paused_payouts()


@shared_task(queue="default")
def expire_cybercell_access():
    return cybercell.expire_officers()
