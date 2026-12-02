import logging

from celery import shared_task
from django.core.cache import cache
from django.utils import timezone

from apps.core.audit import all_streams, verify_chain
from apps.core.health import BEAT_HEARTBEAT_KEY, BEAT_HEARTBEAT_SECONDS

logger = logging.getLogger(__name__)


@shared_task
def beat_heartbeat():
    cache.set(BEAT_HEARTBEAT_KEY, timezone.now().isoformat(), BEAT_HEARTBEAT_SECONDS)
    return True


@shared_task
def verify_audit_chain_task():
    broken = {stream: verify_chain(stream) for stream in all_streams()}
    broken = {stream: sequence for stream, sequence in broken.items() if sequence is not None}
    if broken:
        logger.error("audit_chain_broken", extra={"streams": broken})
    return broken


@shared_task
def ping():
    return "pong"
