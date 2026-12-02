from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsStaffUser
from apps.core.throttles import ReportThrottle
from apps.trust import serializers
from apps.trust.metrics import trust_metrics
from apps.trust.models import Appeal, Flag, Report, RiskAssessment, Strike
from apps.trust.selectors import moderation_queue
from apps.trust.services import moderation, reports, strikes

QUEUE_MODELS = {"report": Report, "content": RiskAssessment, "flag": Flag}
MAX_METRIC_DAYS = 365


class ReportCreateView(APIView):
    throttle_classes = [ReportThrottle]

    def post(self, request):
        serializer = serializers.ReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        report = reports.create_report(
            request.user.profile,
            data["target_profile"],
            data["content_type"],
            data.get("object_id"),
            data["reason"],
            data["details"],
        )
        return Response({"id": report.pk, "status": report.status}, status=status.HTTP_201_CREATED)


class MyStrikesView(APIView):
    def get(self, request):
        own = (
            Strike.objects.filter(profile=request.user.profile)
            .select_related("appeal")
            .order_by("-created_at")
        )
        return Response(serializers.StrikeSerializer(own, many=True).data)


class AppealCreateView(APIView):
    def post(self, request, pk):
        strike = get_object_or_404(Strike.objects.filter(profile=request.user.profile), pk=pk)
        serializer = serializers.AppealCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appeal = strikes.submit_appeal(request.user.profile, strike, serializer.validated_data["text"])
        return Response(serializers.AppealSerializer(appeal).data, status=status.HTTP_201_CREATED)


class ModerationQueueView(APIView):
    permission_classes = [IsStaffUser]

    def get(self, request):
        queue = moderation_queue()
        return Response(
            {
                "reports": serializers.ReportSerializer(queue["reports"], many=True).data,
                "held_content": serializers.RiskAssessmentSerializer(queue["held_content"], many=True).data,
                "flags": serializers.FlagSerializer(queue["flags"], many=True).data,
            }
        )


class QueueDecisionView(APIView):
    permission_classes = [IsStaffUser]

    def post(self, request, kind, pk):
        model = QUEUE_MODELS.get(kind)
        if model is None:
            return Response(status=status.HTTP_404_NOT_FOUND)
        item = get_object_or_404(model, pk=pk)
        serializer = serializers.QueueDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        moderation.decide_queue_item(item, data["action"], request.user, data["reason"])
        return Response({"status": "done"})


class AppealDecisionView(APIView):
    permission_classes = [IsStaffUser]

    def post(self, request, pk):
        appeal = get_object_or_404(Appeal.objects.select_related("strike"), pk=pk)
        serializer = serializers.AppealDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appeal = strikes.decide_appeal(appeal, serializer.validated_data["overturn"], request.user)
        return Response(serializers.AppealSerializer(appeal).data)


class TrustMetricsView(APIView):
    permission_classes = [IsStaffUser]

    def get(self, request):
        try:
            days = int(request.query_params.get("days", "30"))
        except ValueError:
            days = 30
        return Response(trust_metrics(max(1, min(days, MAX_METRIC_DAYS))))
