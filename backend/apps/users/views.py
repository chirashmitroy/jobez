from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.utils.module_loading import import_string
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.authentication import REFRESH_COOKIE, enforce_csrf
from apps.core.exceptions import NotAllowed, SignInFailed
from apps.core.jwt import jwks
from apps.core.network import client_ip
from apps.core.throttles import AuthThrottle, OtpSendThrottle, OtpVerifyThrottle
from apps.users import selectors, serializers
from apps.users.cookies import clear_token_cookies, set_token_cookies
from apps.users.google import verify_google_token
from apps.users.models import Account, PortfolioItem, WorkArea
from apps.users.services import accounts, areas, kyc, phone, tokens

ACCOUNT_DISABLED = "This account is not active."


def reopened_by_handler(account) -> bool:
    return any(import_string(handler)(account) for handler in settings.INACTIVE_SIGN_IN_HANDLERS)


def signed_in_response(request, account):
    if not account.is_active and not reopened_by_handler(account):
        raise NotAllowed(ACCOUNT_DISABLED)
    accounts.record_sign_in(account.profile, request.headers.get("X-Device-Id", "")[:200], client_ip(request))
    body = {"profile": serializers.ProfileSerializer(account.profile).data}
    body.update(selectors.session_status(account.profile))
    response = Response(body)
    set_token_cookies(response, tokens.issue_tokens(account))
    return response


class JwksView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        response = Response(jwks())
        response["Cache-Control"] = "public, max-age=300"
        return response


@method_decorator(ensure_csrf_cookie, name="get")
class CsrfView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


class GoogleSignInView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def post(self, request):
        enforce_csrf(request)
        serializer = serializers.GoogleSignInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        claims = verify_google_token(serializer.validated_data["id_token"])
        account = accounts.account_for_google_claims(claims)
        return signed_in_response(request, account)


class DevLoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = serializers.DevLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account = get_object_or_404(
            Account.objects.select_related("profile"), email=serializer.validated_data["email"].lower()
        )
        return signed_in_response(request, account)


class RefreshView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [AuthThrottle]

    def post(self, request):
        enforce_csrf(request)
        raw_refresh = request.COOKIES.get(REFRESH_COOKIE)
        if not raw_refresh:
            raise SignInFailed(tokens.SIGN_IN_AGAIN)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        set_token_cookies(response, tokens.rotate_refresh_token(raw_refresh))
        return response


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        enforce_csrf(request)
        raw_refresh = request.COOKIES.get(REFRESH_COOKIE)
        if raw_refresh:
            tokens.revoke_refresh_token(raw_refresh)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_token_cookies(response)
        return response


class MeView(APIView):
    def get(self, request):
        profile = request.user.profile
        body = {"profile": serializers.ProfileSerializer(profile).data}
        body.update(selectors.session_status(profile))
        return Response(body)

    def patch(self, request):
        serializer = serializers.ProfileSerializer(request.user.profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile = accounts.update_profile(request.user.profile, serializer.validated_data)
        return Response({"profile": serializers.ProfileSerializer(profile).data})


class PhoneSendOtpView(APIView):
    throttle_classes = [OtpSendThrottle]

    def post(self, request):
        serializer = serializers.PhoneSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone.send_phone_otp(request.user.profile, serializer.validated_data["phone"])
        return Response({"detail": "Code sent."})


class PhoneVerifyView(APIView):
    throttle_classes = [OtpVerifyThrottle]

    def post(self, request):
        serializer = serializers.PhoneVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        profile = phone.verify_phone(request.user.profile, data["phone"], data["otp"])
        return Response({"profile": serializers.ProfileSerializer(profile).data})


class KycStartView(APIView):
    throttle_classes = [AuthThrottle]

    def post(self, request):
        return Response({"redirect_url": kyc.start_kyc(request.user.profile)})


class KycCompleteView(APIView):
    throttle_classes = [AuthThrottle]

    def post(self, request):
        serializer = serializers.KycCompleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = kyc.complete_kyc(request.user.profile, serializer.validated_data["code"])
        return Response({"kyc_status": profile.kyc_status})


class GstinVerifyView(APIView):
    throttle_classes = [AuthThrottle]

    def post(self, request):
        serializer = serializers.GstinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = kyc.verify_profile_gstin(request.user.profile, serializer.validated_data["gstin"])
        return Response({"gstin": profile.gstin})


class LocalityListView(APIView):
    def get(self, request):
        localities = selectors.search_localities(request.query_params.get("search", ""))
        return Response(serializers.LocalitySerializer(localities, many=True).data)


class WorkAreaListView(APIView):
    def get(self, request):
        work_areas = WorkArea.objects.filter(profile=request.user.profile).order_by("id")
        return Response(serializers.WorkAreaSerializer(work_areas, many=True).data)

    def post(self, request):
        serializer = serializers.WorkAreaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        area = areas.add_work_area(request.user.profile, serializer.validated_data)
        return Response(serializers.WorkAreaSerializer(area).data, status=status.HTTP_201_CREATED)


class WorkAreaDetailView(APIView):
    def get_area(self, request, pk):
        return get_object_or_404(WorkArea.objects.filter(profile=request.user.profile), pk=pk)

    def patch(self, request, pk):
        area = self.get_area(request, pk)
        serializer = serializers.WorkAreaSerializer(area, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        area = areas.update_work_area(area, serializer.validated_data)
        return Response(serializers.WorkAreaSerializer(area).data)

    def delete(self, request, pk):
        areas.delete_work_area(self.get_area(request, pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class PortfolioListView(APIView):
    def get(self, request):
        items = PortfolioItem.objects.filter(profile=request.user.profile).order_by("id")
        return Response(serializers.PortfolioItemSerializer(items, many=True).data)

    def post(self, request):
        serializer = serializers.PortfolioItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = areas.save_portfolio_item(request.user.profile, serializer.validated_data)
        return Response(serializers.PortfolioItemSerializer(item).data, status=status.HTTP_201_CREATED)


class PortfolioDetailView(APIView):
    def get_item(self, request, pk):
        return get_object_or_404(PortfolioItem.objects.filter(profile=request.user.profile), pk=pk)

    def patch(self, request, pk):
        item = self.get_item(request, pk)
        serializer = serializers.PortfolioItemSerializer(item, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        item = areas.save_portfolio_item(request.user.profile, serializer.validated_data, item)
        return Response(serializers.PortfolioItemSerializer(item).data)

    def delete(self, request, pk):
        self.get_item(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
