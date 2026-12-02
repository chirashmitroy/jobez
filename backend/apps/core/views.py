from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, authentication_classes, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.core.health import beat_is_fresh, cache_is_up, database_is_up

HEALTH_RESPONSE = inline_serializer(
    "Health", fields={"status": serializers.CharField(), "beat": serializers.CharField()}
)


@extend_schema(responses={200: HEALTH_RESPONSE, 503: HEALTH_RESPONSE})
@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([])
def health(request):
    beat = "ok" if beat_is_fresh() else "stale"
    if database_is_up() and cache_is_up():
        return Response({"status": "ok", "beat": beat})
    return Response({"status": "unavailable", "beat": beat}, status=503)
