from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.workez_bridge.permissions import SignedInternalCall
from apps.workez_bridge.selectors import workspace_state
from apps.workez_bridge.serializers import (
    CheckoutSerializer,
    DataAccessSerializer,
    QuoteOutputSerializer,
    QuoteSerializer,
)
from apps.workez_bridge.services.access import record_support_access
from apps.workez_bridge.services.checkout import (
    buyer,
    record_quote,
    start_extras_checkout,
    start_plan_checkout,
    start_plugin_checkout,
)


class InternalView(APIView):
    authentication_classes = []
    permission_classes = [SignedInternalCall]
    throttle_classes = []


class CheckoutView(InternalView):
    def post(self, request):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        profile = buyer(data["profile_id"])
        if data["kind"] == "PLAN":
            result = start_plan_checkout(
                profile, data["plan_code"], data["workspace_ref"], data["coupon_code"]
            )
        elif data["kind"] == "PLUGIN_BUILD":
            result = start_plugin_checkout(profile, data["workspace_ref"], data["quote_ref"])
        else:
            result = start_extras_checkout(profile, data["kind"], data["workspace_ref"], data["quantity"])
        return Response(result, status=status.HTTP_201_CREATED)


class WorkspaceSubscriptionView(InternalView):
    def get(self, request, workspace_ref):
        return Response(workspace_state(workspace_ref))


class QuoteView(InternalView):
    def post(self, request):
        serializer = QuoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        quote = record_quote(buyer(data.pop("profile_id")), data)
        return Response(QuoteOutputSerializer(quote).data, status=status.HTTP_201_CREATED)


class DataAccessView(InternalView):
    def post(self, request):
        serializer = DataAccessSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access = record_support_access(serializer.validated_data)
        return Response({"id": access.pk}, status=status.HTTP_201_CREATED)
