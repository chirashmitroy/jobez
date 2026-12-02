from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer


def push_to_group(group: str, event_type: str, payload: dict) -> None:
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(group, {"type": "push", "event": event_type, "payload": payload})
