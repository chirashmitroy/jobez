import hashlib

from django.conf import settings


def salted_hash(value: str) -> str:
    return hashlib.sha256(f"{value}{settings.DEVICE_SALT}".encode()).hexdigest()
