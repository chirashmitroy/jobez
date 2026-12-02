from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing.permissions import HasActivePlan
from apps.core.downloads import private_file_response
from apps.core.scanning import require_clean
from apps.core.throttles import UploadThrottle, WebhookThrottle
from apps.verification import serializers
from apps.verification.models import Credential, SkillAssessment
from apps.verification.services import assessments, cases, credentials, digilocker


def own_credentials(request):
    return Credential.objects.filter(profile=request.user.profile).prefetch_related("skills", "cases")


class CredentialListView(APIView):
    def get_throttles(self):
        return [UploadThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request):
        items = own_credentials(request).order_by("-created_at")
        return Response(serializers.CredentialSerializer(items, many=True).data)

    def post(self, request):
        serializer = serializers.CredentialWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        credential = credentials.save_credential(request.user.profile, serializer.validated_data)
        return Response(serializers.CredentialSerializer(credential).data, status=status.HTTP_201_CREATED)


class CredentialDetailView(APIView):
    def get_own(self, request, pk):
        return get_object_or_404(own_credentials(request), pk=pk)

    def get(self, request, pk):
        return Response(serializers.CredentialSerializer(self.get_own(request, pk)).data)

    def patch(self, request, pk):
        credential = self.get_own(request, pk)
        serializer = serializers.CredentialWriteSerializer(credential, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        credential = credentials.save_credential(request.user.profile, serializer.validated_data, credential)
        return Response(serializers.CredentialSerializer(credential).data)


class CredentialDocumentView(APIView):
    def get(self, request, pk):
        credential = get_object_or_404(own_credentials(request), pk=pk)
        require_clean(credential.scan_status)
        return private_file_response(credential.document, f"credential-{credential.pk}")


class CredentialVerifyView(APIView):
    permission_classes = [HasActivePlan]

    def post(self, request, pk):
        credential = get_object_or_404(own_credentials(request), pk=pk)
        case, checkout = cases.request_manual_verification(request.user.profile, credential)
        body = {"case": serializers.VerificationCaseSerializer(case).data, "checkout": checkout}
        return Response(body, status=status.HTTP_201_CREATED)


class DigilockerStartView(APIView):
    def post(self, request):
        return Response({"redirect_url": digilocker.start_digilocker(request.user.profile)})


class DigilockerCallbackView(APIView):
    def post(self, request):
        serializer = serializers.DigilockerCallbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token, documents = digilocker.fetch_documents(request.user.profile, serializer.validated_data["code"])
        return Response({"token": token, "documents": documents})


class DigilockerImportView(APIView):
    def post(self, request):
        serializer = serializers.DigilockerImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return Response(digilocker.import_documents(request.user.profile, data["token"], data["doc_ids"]))


class AssessmentListView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request):
        own = SkillAssessment.objects.filter(profile=request.user.profile).select_related("skill")
        return Response(serializers.SkillAssessmentSerializer(own.order_by("-created_at"), many=True).data)

    def post(self, request):
        serializer = serializers.AssessmentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        assessment, checkout = assessments.request_assessment(
            request.user.profile, serializer.validated_data["skill"]
        )
        body = {"assessment": serializers.SkillAssessmentSerializer(assessment).data, "checkout": checkout}
        return Response(body, status=status.HTTP_201_CREATED)


class AssessmentWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [WebhookThrottle]

    def post(self, request):
        assessments.handle_assessment_webhook(request)
        return Response({"status": "ok"})
