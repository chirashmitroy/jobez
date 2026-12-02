import hashlib
import hmac

from django.conf import settings
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.sandbox.models import SandboxOrder, SandboxPayment, SandboxPayout, SandboxRefund
from apps.sandbox.services import deliveries_for, new_id, queue_webhook, razorpay_event
from apps.sandbox.views.auth import basic_auth_ok, json_body, unauthorised

SIMULATIONS = ["success", "failure", "success_delayed", "success_duplicate", "chargeback_later"]
TEST_CARDS = ["4111 1111 1111 1111", "5555 5555 5555 4444", "4000 0000 0000 0002"]
BANKS = ["State Bank of India", "HDFC Bank", "ICICI Bank", "Axis Bank"]
DELAYED_SECONDS = 120


def checkout_signature(order_id: str, payment_id: str) -> str:
    message = f"{order_id}|{payment_id}".encode()
    return hmac.new(settings.SANDBOX_KEY_SECRET.encode(), message, hashlib.sha256).hexdigest()


def order_json(order: SandboxOrder) -> dict:
    return {"id": order.order_id, "amount": order.amount, "currency": order.currency, "status": order.status}


def payment_entity(payment: SandboxPayment) -> dict:
    return {
        "id": payment.payment_id,
        "order_id": payment.order.order_id,
        "amount": payment.order.amount,
        "currency": payment.order.currency,
        "status": payment.status,
        "method": payment.method,
        "fingerprint": payment.fingerprint,
    }


@csrf_exempt
@require_POST
def create_order(request):
    if not basic_auth_ok(request):
        return unauthorised()
    data = json_body(request)
    order = SandboxOrder.objects.create(
        order_id=new_id("order"),
        amount=int(data.get("amount", 0)),
        currency=str(data.get("currency", "INR"))[:3],
        receipt=str(data.get("receipt", ""))[:80],
    )
    return JsonResponse(order_json(order))


def payment_status(request, payment_id):
    if not basic_auth_ok(request):
        return unauthorised()
    payment = SandboxPayment.objects.select_related("order").filter(payment_id=payment_id).first()
    if payment is None:
        payment = SandboxPayment.objects.select_related("order").filter(order__order_id=payment_id).first()
    if payment is None:
        raise Http404
    return JsonResponse(payment_entity(payment))


def capture(order: SandboxOrder, method: str, fingerprint: str, delay: int = 0) -> SandboxPayment:
    payment = SandboxPayment.objects.create(
        payment_id=new_id("pay"), order=order, method=method, status="captured", fingerprint=fingerprint
    )
    event = razorpay_event("payment.captured", "payment", payment_entity(payment))
    queue_webhook("payments", "payment.captured", event, payment.payment_id, delay)
    return payment


def fail(order: SandboxOrder, method: str) -> SandboxPayment:
    payment = SandboxPayment.objects.create(
        payment_id=new_id("pay"), order=order, method=method, status="failed"
    )
    queue_webhook(
        "payments",
        "payment.failed",
        razorpay_event("payment.failed", "payment", payment_entity(payment)),
        payment.payment_id,
    )
    return payment


def run_simulation(order: SandboxOrder, action: str, simulate: str, method: str, fingerprint: str):
    if action == "fail" or simulate == "failure":
        return fail(order, method)
    delay = DELAYED_SECONDS if simulate == "success_delayed" else 0
    payment = capture(order, method, fingerprint, delay)
    if simulate == "success_duplicate":
        capture(order, method, fingerprint)
    if simulate == "chargeback_later":
        order.simulate = "chargeback_later"
    order.status = "paid"
    order.save(update_fields=["status", "simulate"])
    return payment


def return_redirect(return_url: str, order: SandboxOrder, payment: SandboxPayment):
    signature = checkout_signature(order.order_id, payment.payment_id)
    params = (
        f"razorpay_order_id={order.order_id}&razorpay_payment_id={payment.payment_id}"
        f"&razorpay_signature={signature}&status={payment.status}"
    )
    separator = "&" if "?" in return_url else "?"
    return HttpResponseRedirect(f"{return_url}{separator}{params}")


def checkout(request, order_id):
    order = get_object_or_404(SandboxOrder, order_id=order_id)
    return_url = request.GET.get("return_url", settings.FRONTEND_ORIGIN)
    if not url_has_allowed_host_and_scheme(return_url, allowed_hosts=None) and not return_url.startswith(
        settings.FRONTEND_ORIGIN
    ):
        return_url = settings.FRONTEND_ORIGIN
    if request.method == "POST":
        action = request.POST.get("action", "pay")
        if action == "close":
            return HttpResponseRedirect(f"{return_url}?status=closed")
        simulate = request.POST.get("simulate", "success")
        fingerprint = hashlib.sha256(request.POST.get("card", "upi").encode()).hexdigest()[:32]
        payment = run_simulation(order, action, simulate, request.POST.get("method", "upi"), fingerprint)
        return return_redirect(return_url, order, payment)
    context = {
        "order": order,
        "rupees": order.amount / 100,
        "simulations": SIMULATIONS,
        "cards": TEST_CARDS,
        "banks": BANKS,
        "return_url": return_url,
    }
    return render(request, "sandbox/checkout.html", context)


@csrf_exempt
@require_POST
def refund_payment(request, payment_id):
    if not basic_auth_ok(request):
        return unauthorised()
    payment = get_object_or_404(SandboxPayment, payment_id=payment_id)
    amount = int(json_body(request).get("amount", payment.order.amount))
    refund = SandboxRefund.objects.create(
        refund_id=new_id("rfnd"), payment=payment, amount=amount, status="processed"
    )
    entity = {
        "id": refund.refund_id,
        "payment_id": payment.payment_id,
        "amount": amount,
        "status": "processed",
    }
    queue_webhook(
        "payments",
        "refund.processed",
        razorpay_event("refund.processed", "refund", entity),
        refund.refund_id,
        5,
    )
    return JsonResponse(
        {"id": refund.refund_id, "payment_id": payment.payment_id, "amount": amount, "status": "pending"}
    )


@csrf_exempt
@require_POST
def create_payout(request):
    if not basic_auth_ok(request):
        return unauthorised()
    data = json_body(request)
    payout = SandboxPayout.objects.create(
        payout_id=new_id("pout"),
        amount=int(data.get("amount", 0)),
        reference=str(data.get("reference_id", ""))[:80],
        beneficiary=data.get("beneficiary", {}) if isinstance(data.get("beneficiary"), dict) else {},
    )
    return JsonResponse({"id": payout.payout_id, "status": payout.status, "amount": payout.amount})


@csrf_exempt
@require_POST
def validate_fund_account(request):
    if not basic_auth_ok(request):
        return unauthorised()
    data = json_body(request)
    account = str(data.get("vpa") or data.get("account_number") or "")
    if not account or account == "fail@upi":
        return JsonResponse({"active": False, "registered_name": ""})
    return JsonResponse({"active": True, "registered_name": str(data.get("name", "Sandbox Holder"))[:80]})


def payments_page(request):
    if request.method == "POST":
        payment = get_object_or_404(
            SandboxPayment.objects.select_related("order"), payment_id=request.POST.get("payment_id")
        )
        event = request.POST.get("event", "payment.dispute.lost")
        if event in ("payment.dispute.created", "payment.dispute.lost", "payment.dispute.won"):
            queue_webhook(
                "payments",
                event,
                razorpay_event(event, "payment", payment_entity(payment)),
                payment.payment_id,
            )
        return HttpResponseRedirect(request.path)
    orders = SandboxOrder.objects.prefetch_related("payments__refunds").order_by("-created_at")[:100]
    related = [payment.payment_id for order in orders for payment in order.payments.all()]
    related += [
        refund.refund_id
        for order in orders
        for payment in order.payments.all()
        for refund in payment.refunds.all()
    ]
    return render(request, "sandbox/payments.html", {"orders": orders, "deliveries": deliveries_for(related)})


def payouts_page(request):
    if request.method == "POST":
        payout = get_object_or_404(SandboxPayout, payout_id=request.POST.get("payout_id"))
        outcome = "processed" if request.POST.get("action") == "processed" else "failed"
        payout.status = outcome
        payout.save(update_fields=["status"])
        entity = {
            "id": payout.payout_id,
            "amount": payout.amount,
            "reference_id": payout.reference,
            "status": outcome,
        }
        queue_webhook(
            "payouts",
            f"payout.{outcome}",
            razorpay_event(f"payout.{outcome}", "payout", entity),
            payout.payout_id,
        )
        return HttpResponseRedirect(request.path)
    payouts = SandboxPayout.objects.order_by("-created_at")[:100]
    deliveries = deliveries_for(payout.payout_id for payout in payouts)
    return render(request, "sandbox/payouts.html", {"payouts": payouts, "deliveries": deliveries})
