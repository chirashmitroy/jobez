import json
from dataclasses import dataclass, field

from django.conf import settings

from apps.core.exceptions import RuleBroken
from apps.core.sandbox_client import sandbox_request, sandbox_url
from apps.core.signing import signature_matches

BAD_SIGNATURE = "Invalid webhook signature."
PAID = "PAID"
FAILED = "FAILED"


@dataclass
class WebhookResult:
    event_id: str
    reference: str
    status: str
    payment_fingerprint: str = ""
    event: str = ""
    payment_id: str = ""
    entity: dict = field(default_factory=dict)


class PaymentGateway:
    name = "gateway"

    def start_checkout(self, kind, reference, amount, currency, profile):
        raise NotImplementedError

    def parse_webhook(self, request):
        raise NotImplementedError


class DummyGateway(PaymentGateway):
    name = "dummy"

    def start_checkout(self, kind, reference, amount, currency, profile):
        order_id = f"dummy_order_{reference}"
        return {"provider": self.name, "order_id": order_id, "amount": str(amount), "currency": currency}

    def parse_webhook(self, request):
        raw_body = request.body
        signature = request.headers.get("X-Dummy-Signature", "")
        if not signature_matches(raw_body, signature, settings.PAYMENT_WEBHOOK_SECRET):
            raise RuleBroken(BAD_SIGNATURE)
        try:
            payload = json.loads(raw_body)
            default_event = "payment.captured" if payload.get("status") == "paid" else "payment.failed"
            event = payload.get("event", default_event)
            return WebhookResult(
                event_id=str(payload["event_id"]),
                reference=str(payload.get("order_id", "")),
                status=PAYMENT_EVENTS.get(event, event),
                payment_fingerprint=str(payload.get("fingerprint", ""))[:128],
                event=event,
                payment_id=str(payload.get("payment_id", "")),
                entity=payload.get("entity", {}),
            )
        except (ValueError, KeyError, TypeError) as error:
            raise RuleBroken("Malformed webhook.") from error

    def payment_status(self, order_id):
        return {"id": "", "status": "created"}

    def refund(self, payment_id, amount):
        return {"id": f"rfnd_dummy_{payment_id}_{amount}"}


PAYMENT_EVENTS = {"payment.captured": PAID, "payment.failed": FAILED}


def paise(amount) -> int:
    return int(round(float(amount) * 100))


class SandboxGateway(PaymentGateway):
    name = "razorpay-sandbox"

    def start_checkout(self, kind, reference, amount, currency, profile):
        order = sandbox_request(
            "POST",
            "/sandbox/api/orders/",
            {"amount": paise(amount), "currency": currency, "receipt": reference},
        )
        return_url = f"{settings.FRONTEND_ORIGIN}/billing/return"
        return {
            "provider": self.name,
            "order_id": order["id"],
            "amount": order["amount"],
            "currency": order["currency"],
            "key_id": settings.SANDBOX_KEY_ID,
            "checkout_url": sandbox_url(f"/sandbox/checkout/{order['id']}/?return_url={return_url}"),
        }

    def parse_webhook(self, request):
        raw_body = request.body
        if not signature_matches(
            raw_body, request.headers.get("X-Razorpay-Signature", ""), settings.PAYMENT_WEBHOOK_SECRET
        ):
            raise RuleBroken(BAD_SIGNATURE)
        try:
            payload = json.loads(raw_body)
            event = payload["event"]
            entity = next(iter(payload["payload"].values()))["entity"]
        except (ValueError, KeyError, TypeError, StopIteration) as error:
            raise RuleBroken("Malformed webhook.") from error
        return WebhookResult(
            event_id=request.headers.get("X-Razorpay-Event-Id", "")[:120]
            or f"{event}:{entity.get('id', '')}",
            reference=str(entity.get("order_id", "")),
            status=PAYMENT_EVENTS.get(event, event),
            payment_fingerprint=str(entity.get("fingerprint", ""))[:128],
            event=event,
            payment_id=str(entity.get("payment_id") or entity.get("id", "")),
            entity=entity,
        )

    def payment_status(self, payment_or_order_id):
        return sandbox_request("GET", f"/sandbox/api/payments/{payment_or_order_id}/")

    def refund(self, payment_id, amount):
        return sandbox_request(
            "POST", f"/sandbox/api/payments/{payment_id}/refund/", {"amount": paise(amount)}
        )


@dataclass
class BeneficiaryCheck:
    active: bool
    registered_name: str


class PayoutProvider:
    def validate_beneficiary(self, details: dict) -> BeneficiaryCheck:
        raise NotImplementedError

    def create_payout(self, amount, beneficiary: dict, reference: str) -> str:
        raise NotImplementedError


class DummyPayoutProvider(PayoutProvider):
    def validate_beneficiary(self, details):
        account = details.get("vpa") or details.get("account_number") or ""
        return BeneficiaryCheck(
            active=bool(account) and account != "fail@upi", registered_name=details.get("name", "")
        )

    def create_payout(self, amount, beneficiary, reference):
        return f"pout_dummy_{reference}"


class SandboxPayoutProvider(PayoutProvider):
    def validate_beneficiary(self, details):
        result = sandbox_request("POST", "/sandbox/api/fund-accounts/validate/", details)
        return BeneficiaryCheck(active=result["active"], registered_name=result["registered_name"])

    def create_payout(self, amount, beneficiary, reference):
        payload = {"amount": paise(amount), "reference_id": reference, "beneficiary": beneficiary}
        return sandbox_request("POST", "/sandbox/api/payouts/", payload)["id"]
