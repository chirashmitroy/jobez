from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cases import serializers
from apps.cases.models import CaseEvidence, Payout, Visibility
from apps.cases.selectors.parties import cases_for_party, party_case, party_view
from apps.cases.services import claims, evidence, flow, opening, payouts
from apps.core.downloads import private_file_response
from apps.core.scanning import require_clean
from apps.core.throttles import CaseEvidenceThrottle, CaseOpenThrottle, WebhookThrottle


def case_or_404(request, pk):
    case = party_case(request.user.profile, pk)
    if case is None:
        raise Http404
    return case


class CaseListView(APIView):
    def get_throttles(self):
        return [CaseOpenThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request):
        own = cases_for_party(request.user.profile).select_related("complainant", "respondent")
        return Response(serializers.PartyCaseSerializer(own, many=True).data)

    def post(self, request):
        serializer = serializers.CaseCreateSerializer(
            data=request.data, context={"profile": request.user.profile}
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        case = opening.open_case(request.user.profile, data.pop("kind"), data)
        return Response(serializers.PartyCaseSerializer(case).data, status=status.HTTP_201_CREATED)


class CaseDetailView(APIView):
    def get(self, request, pk):
        view = party_view(case_or_404(request, pk), request.user.profile)
        return Response(
            {
                "case": serializers.PartyCaseSerializer(view["case"]).data,
                "statements": serializers.StatementSerializer(view["statements"], many=True).data,
                "evidence": serializers.EvidenceSerializer(view["evidence"], many=True).data,
                "events": serializers.EventSerializer(view["events"], many=True).data,
            }
        )


class StatementView(APIView):
    def post(self, request, pk):
        case = case_or_404(request, pk)
        serializer = serializers.StatementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        statement = evidence.add_statement(case, request.user, serializer.validated_data["body"])
        return Response(serializers.StatementSerializer(statement).data, status=status.HTTP_201_CREATED)


class EvidenceView(APIView):
    throttle_classes = [CaseEvidenceThrottle]

    def post(self, request, pk):
        case = case_or_404(request, pk)
        serializer = serializers.EvidenceCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = evidence.add_evidence(case, request.user, serializer.validated_data)
        return Response(serializers.EvidenceSerializer(item).data, status=status.HTTP_201_CREATED)


class EvidenceFileView(APIView):
    def get(self, request, pk, evidence_id):
        case = case_or_404(request, pk)
        visible = party_view(case, request.user.profile)["evidence"]
        item = get_object_or_404(CaseEvidence, pk=evidence_id, case=case, visibility=Visibility.PARTIES)
        if item not in visible:
            raise Http404
        require_clean(item.scan_status)
        return private_file_response(item.file, item.file_name or f"evidence-{item.pk}")


class AppealView(APIView):
    def post(self, request, pk):
        case = case_or_404(request, pk)
        serializer = serializers.AppealSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        flow.appeal(case, request.user.profile, serializer.validated_data["text"])
        return Response(serializers.PartyCaseSerializer(case).data)


class WithdrawView(APIView):
    def post(self, request, pk):
        case = flow.withdraw(case_or_404(request, pk), request.user.profile)
        return Response(serializers.PartyCaseSerializer(case).data)


class ClaimCreateView(APIView):
    throttle_classes = [CaseOpenThrottle]

    def post(self, request):
        serializer = serializers.ClaimCreateSerializer(
            data=request.data, context={"profile": request.user.profile}
        )
        serializer.is_valid(raise_exception=True)
        case = claims.open_claim(request.user.profile, dict(serializer.validated_data))
        return Response(serializers.PartyCaseSerializer(case).data, status=status.HTTP_201_CREATED)


class ClaimFromDisputeView(APIView):
    throttle_classes = [CaseOpenThrottle]

    def post(self, request, pk):
        dispute = case_or_404(request, pk)
        serializer = serializers.ClaimFromDisputeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        case = claims.claim_from_dispute(dispute, request.user.profile, dict(serializer.validated_data))
        return Response(serializers.PartyCaseSerializer(case).data, status=status.HTTP_201_CREATED)


class BeneficiaryView(APIView):
    def get(self, request, pk):
        case = case_or_404(request, pk)
        own = Payout.objects.filter(case=case, profile=request.user.profile).order_by("-created_at")
        return Response(serializers.PayoutSerializer(own, many=True).data)

    def post(self, request, pk):
        case = case_or_404(request, pk)
        serializer = serializers.BeneficiaryInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payout = payouts.set_beneficiary(case, request.user.profile, serializer.validated_data)
        return Response(serializers.PayoutSerializer(payout).data)


class PayoutWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [WebhookThrottle]

    def post(self, request):
        payouts.handle_payout_webhook(request)
        return Response({"ok": True})
