import ipaddress
import time

from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import BasePermission

from apps.workez_bridge.signing import request_signature, same_signature

TIMESTAMP_HEADER = "X-Workez-Timestamp"
SIGNATURE_HEADER = "X-Workez-Signature"


def from_internal_network(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in ipaddress.ip_network(network, strict=False) for network in settings.INTERNAL_NETWORKS)


def fresh_timestamp(value: str) -> bool:
    if not value.isdigit():
        return False
    return abs(time.time() - int(value)) <= settings.WORKEZ_SIGNATURE_MAX_AGE_SECONDS


def first_use(signature: str) -> bool:
    return cache.add(
        f"workez:signature:{signature}", 1, timeout=settings.WORKEZ_SIGNATURE_MAX_AGE_SECONDS * 2
    )


class SignedInternalCall(BasePermission):
    def has_permission(self, request, view):
        secret = settings.WORKEZ_SERVICE_SECRET
        if not secret or not from_internal_network(request.META.get("REMOTE_ADDR", "")):
            raise NotFound()
        timestamp = request.headers.get(TIMESTAMP_HEADER, "")
        given = request.headers.get(SIGNATURE_HEADER, "")
        expected = request_signature(secret, request.method, request.get_full_path(), timestamp, request.body)
        if not fresh_timestamp(timestamp) or not same_signature(expected, given) or not first_use(given):
            raise PermissionDenied("The signature check failed.")
        return True
