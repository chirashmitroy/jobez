from django.core.cache import cache
from django.db import DatabaseError, connection
from redis.exceptions import RedisError

HEALTH_CACHE_KEY = "health:ping"
BEAT_HEARTBEAT_KEY = "health:beat"
BEAT_HEARTBEAT_SECONDS = 10 * 60


def database_is_up() -> bool:
    try:
        connection.ensure_connection()
        return connection.is_usable()
    except DatabaseError:
        return False


def cache_is_up() -> bool:
    try:
        cache.set(HEALTH_CACHE_KEY, "ok", 5)
        return cache.get(HEALTH_CACHE_KEY) == "ok"
    except RedisError:
        return False


def beat_is_fresh() -> bool:
    try:
        return cache.get(BEAT_HEARTBEAT_KEY) is not None
    except RedisError:
        return False
