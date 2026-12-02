import hashlib
import hmac

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.billing import selectors, serializers
from apps.billing.models import BillingProfile, CreditNote, Invoice, Payment, Subscription
from apps.billing.services import coupons, lifecycle, payments, refunds, subscriptions
from apps.core.downloads import private_file_response
from apps.core.exceptions import RuleBroken
from apps.core.throttles import ScopedThrottle, WebhookThrottle


class CouponCheckThrottle(ScopedThrottle):
    scope = "coupon_check"


class RefundRequestThrottle(ScopedThrottle):
    scope = "refund_request"


class PlanListView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(serializers.PlanSerializer(selectors.active_plans(), many=True).data)


class BillingProfileView(APIView):
    def get(self, request):
        billing = get_object_or_404(BillingProfile, profile=request.user.profile)
        return Response(serializers.BillingProfileSerializer(billing).data)

    def put(self, request):
        billing = BillingProfile.objects.filter(profile=request.user.profile).first()
        serializer = serializers.BillingProfileSerializer(billing, data=request.data)
        serializer.is_valid(raise_exception=True)
        billing = serializer.save(profile=request.user.profile)
        return Response(serializers.BillingProfileSerializer(billing).data)


class CouponCheckView(APIView):
    throttle_classes = [CouponCheckThrottle]

    def post(self, request):
        serializer = serializers.CouponCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        discount = coupons.preview_discount(data["code"], request.user.profile, data["plan"])
        return Response({"discount": str(discount), "price": str(data["plan"].price - discount)})


class SubscriptionListView(APIView):
    def get(self, request):
        own = selectors.subscriptions_of(request.user.profile)
        return Response(serializers.SubscriptionSerializer(own, many=True).data)

    def post(self, request):
        serializer = serializers.SubscriptionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        subscription, checkout = subscriptions.start_subscription(
            request.user.profile, data["plan"], data["coupon_code"]
        )
        body = {"subscription": serializers.SubscriptionSerializer(subscription).data, "checkout": checkout}
        return Response(body, status=status.HTTP_201_CREATED)


class SubscriptionCancelView(APIView):
    def post(self, request, pk):
        subscription = get_object_or_404(Subscription.objects.filter(profile=request.user.profile), pk=pk)
        lifecycle.cancel_subscription(subscription, request.user.profile)
        return Response(serializers.SubscriptionSerializer(subscription).data)


class PurchaseListView(APIView):
    def get(self, request):
        own = selectors.purchases_of(request.user.profile)
        return Response(serializers.PurchaseSerializer(own, many=True).data)


class InvoiceListView(APIView):
    def get(self, request):
        return Response(
            serializers.InvoiceSerializer(selectors.invoices_of(request.user.profile), many=True).data
        )


class InvoicePdfView(APIView):
    def get(self, request, pk):
        invoice = get_object_or_404(Invoice.objects.filter(profile=request.user.profile), pk=pk)
        return private_file_response(invoice.pdf, f"{invoice.number.replace('/', '-')}.pdf")


class CreditNoteListView(APIView):
    def get(self, request):
        notes = selectors.credit_notes_of(request.user.profile)
        return Response(serializers.CreditNoteSerializer(notes, many=True).data)


class CreditNotePdfView(APIView):
    def get(self, request, pk):
        note = get_object_or_404(CreditNote.objects.filter(invoice__profile=request.user.profile), pk=pk)
        return private_file_response(note.pdf, f"{note.number.replace('/', '-')}.pdf")


class RefundListView(APIView):
    def get_throttles(self):
        return [RefundRequestThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request):
        return Response(
            serializers.RefundSerializer(selectors.refunds_of(request.user.profile), many=True).data
        )

    def post(self, request):
        serializer = serializers.RefundRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payment = get_object_or_404(
            Payment.objects.filter(profile=request.user.profile), pk=serializer.validated_data["payment_id"]
        )
        refund = refunds.request_cooling_off_refund(request.user.profile, payment)
        return Response(serializers.RefundSerializer(refund).data, status=status.HTTP_201_CREATED)


class CheckoutVerifyView(APIView):
    def post(self, request):
        serializer = serializers.CheckoutVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        message = f"{data['razorpay_order_id']}|{data['razorpay_payment_id']}".encode()
        expected = hmac.new(settings.SANDBOX_KEY_SECRET.encode(), message, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, data["razorpay_signature"]):
            raise RuleBroken("Payment signature did not match.")
        return Response({"status": "processing"})


class PaymentWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [WebhookThrottle]

    def post(self, request):
        payments.handle_payment_webhook(request)
        return Response({"status": "ok"})
