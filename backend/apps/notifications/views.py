import json

from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import RuleBroken
from apps.core.pagination import FeedCursorPagination
from apps.core.signing import signature_matches
from apps.core.throttles import WebhookThrottle
from apps.notifications import selectors, services
from apps.notifications.delivery import record_sms_report
from apps.notifications.models import NotificationPreference
from apps.notifications.preferences import preferences_of
from apps.notifications.serializers import (
    MarkReadSerializer,
    NotificationSerializer,
    PreferenceSerializer,
    PreferenceUpdateSerializer,
    SmsReportSerializer,
)


class NotificationListView(APIView):
    def get(self, request):
        notifications = selectors.notifications_for(
            request.user.profile, request.query_params.get("is_read"), request.query_params.get("category")
        )
        paginator = FeedCursorPagination()
        page = paginator.paginate_queryset(notifications, request, view=self)
        return paginator.get_paginated_response(NotificationSerializer(page, many=True).data)


class NotificationReadView(APIView):
    def post(self, request):
        serializer = MarkReadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = services.mark_read(request.user.profile, serializer.validated_data.get("ids"))
        return Response({"updated": updated})


class PreferencesView(APIView):
    def get(self, request):
        return Response(PreferenceSerializer(preferences_of(request.user.profile), many=True).data)

    def patch(self, request):
        serializer = PreferenceUpdateSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        for item in serializer.validated_data:
            values = {key: item[key] for key in ("realtime", "sms") if key in item}
            NotificationPreference.objects.update_or_create(
                profile=request.user.profile, category=item["category"], defaults=values
            )
        return Response(PreferenceSerializer(preferences_of(request.user.profile), many=True).data)


class SmsReportWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [WebhookThrottle]

    def post(self, request):
        signature = request.headers.get("X-Sms-Signature", "")
        if not signature_matches(request.body, signature, settings.SMS_WEBHOOK_SECRET):
            raise RuleBroken("Invalid webhook signature.")
        try:
            payload = json.loads(request.body)
        except ValueError as error:
            raise RuleBroken("Malformed webhook.") from error
        serializer = SmsReportSerializer(data=payload)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return Response({"updated": record_sms_report(data["message_id"], data["status"])})
