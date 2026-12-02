from django.core.cache import cache

SOCKET_KEY_SECONDS = 86400


def user_group(profile_id: int) -> str:
    return f"user.{profile_id}"


def socket_key(profile_id: int) -> str:
    return f"sockets:{profile_id}"


def socket_opened(profile_id: int) -> None:
    cache.add(socket_key(profile_id), 0, SOCKET_KEY_SECONDS)
    cache.incr(socket_key(profile_id))


def socket_closed(profile_id: int) -> None:
    if cache.get(socket_key(profile_id)):
        cache.decr(socket_key(profile_id))


def has_open_socket(profile_id: int) -> bool:
    return bool(cache.get(socket_key(profile_id)))


def notification_payload(notification) -> dict:
    return {
        "id": notification.pk,
        "category": notification.category,
        "title": notification.title,
        "body": notification.body,
        "data": notification.data,
        "created_at": notification.created_at.isoformat(),
    }
