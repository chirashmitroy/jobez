from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.downloads import private_file_response
from apps.core.network import client_ip
from apps.core.throttles import DataRequestThrottle
from apps.privacy import selectors, serializers
from apps.privacy.models import DataRequest, Nominee
from apps.privacy.services import consent, erasure, requests
from apps.users.cookies import clear_token_cookies


class ConsentView(APIView):
    def post(self, request):
        serializer = serializers.ConsentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        state = consent.record_consent(
            request.user.profile,
            data["notice_version"],
            data["age_confirmed"],
            data["purposes"],
            client_ip(request),
        )
        return Response({"consents": state, **selectors.privacy_session_status(request.user.profile)})


class PrivacyInfoView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(selectors.privacy_info())


class MyConsentsView(APIView):
    def get(self, request):
        return Response(consent.consent_state(request.user.profile))

    def patch(self, request):
        serializer = serializers.ConsentChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        state = consent.change_consents(
            request.user.profile, serializer.validated_data["consents"], client_ip(request)
        )
        return Response(state)


class DataRequestListView(APIView):
    def get_throttles(self):
        return [DataRequestThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request):
        own = DataRequest.objects.filter(profile=request.user.profile).order_by("-created_at")
        return Response(serializers.DataRequestSerializer(own, many=True).data)

    def post(self, request):
        serializer = serializers.DataRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        created = requests.create_request(request.user.profile, data["kind"], data["details"])
        response = Response(serializers.DataRequestSerializer(created).data, status=status.HTTP_201_CREATED)
        if created.kind == DataRequest.Kind.ERASURE:
            clear_token_cookies(response)
        return response


def own_request(request, pk):
    return get_object_or_404(DataRequest, pk=pk, profile=request.user.profile)


class DataRequestCancelView(APIView):
    def post(self, request, pk):
        cancelled = erasure.cancel_erasure(own_request(request, pk), request.user.profile)
        return Response(serializers.DataRequestSerializer(cancelled).data)


class DataRequestDownloadView(APIView):
    def get(self, request, pk):
        export = requests.export_for_download(own_request(request, pk), request.user.profile)
        return private_file_response(export.result_file, f"my-data-{export.pk}.zip")


class NomineeView(APIView):
    def get(self, request):
        nominee = get_object_or_404(Nominee, profile=request.user.profile)
        return Response(serializers.NomineeSerializer(nominee).data)

    def put(self, request):
        serializer = serializers.NomineeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        nominee = requests.save_nominee(request.user.profile, serializer.validated_data)
        return Response(serializers.NomineeSerializer(nominee).data)
