import hashlib
import json

from django.db import transaction
from django.utils import timezone

from apps.core.models import AuditChainHead, AuditEntry

GENESIS_HASH = "0" * 64


def json_safe(data):
    return json.loads(json.dumps(data or {}, default=str))


def target_label(target):
    if target is None:
        return "", ""
    return f"{target._meta.app_label}.{target._meta.model_name}", str(target.pk)


def canonical_json(entry):
    payload = {
        "stream": entry.stream,
        "sequence": entry.sequence,
        "actor_id": entry.actor_id,
        "action": entry.action,
        "target_type": entry.target_type,
        "target_id": entry.target_id,
        "data": entry.data,
        "created_at": entry.created_at.isoformat(),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def compute_hash(prev_hash, entry):
    return hashlib.sha256((prev_hash + canonical_json(entry)).encode()).hexdigest()


def append_audit(stream: str, actor, action: str, target=None, data=None) -> AuditEntry:
    target_type, target_id = target_label(target)
    with transaction.atomic():
        head, _ = AuditChainHead.objects.select_for_update().get_or_create(
            stream=stream, defaults={"last_sequence": 0, "last_hash": GENESIS_HASH}
        )
        entry = AuditEntry(
            stream=stream,
            sequence=head.last_sequence + 1,
            actor=actor,
            action=action,
            target_type=target_type,
            target_id=target_id,
            data=json_safe(data),
            prev_hash=head.last_hash,
            created_at=timezone.now(),
        )
        entry.hash = compute_hash(entry.prev_hash, entry)
        entry.save()
        head.last_sequence = entry.sequence
        head.last_hash = entry.hash
        head.save(update_fields=["last_sequence", "last_hash"])
    return entry


def verify_chain(stream: str):
    expected_prev = GENESIS_HASH
    expected_sequence = 1
    entries = AuditEntry.objects.filter(stream=stream).order_by("sequence")
    for entry in entries.iterator(chunk_size=2000):
        if entry.sequence != expected_sequence or entry.prev_hash != expected_prev:
            return entry.sequence
        if compute_hash(entry.prev_hash, entry) != entry.hash:
            return entry.sequence
        expected_prev = entry.hash
        expected_sequence += 1
    head = AuditChainHead.objects.filter(stream=stream).first()
    if head and (head.last_sequence != expected_sequence - 1 or head.last_hash != expected_prev):
        return expected_sequence
    return None


def all_streams():
    return AuditChainHead.objects.order_by("stream").values_list("stream", flat=True)
