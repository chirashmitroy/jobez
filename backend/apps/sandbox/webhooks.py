import hashlib
import hmac

from django.conf import settings

WEBHOOK_TARGETS = {
    "payments": ("/api/billing/webhook/", "X-Razorpay-Signature", "PAYMENT_WEBHOOK_SECRET"),
    "payouts": ("/api/cases/payouts/webhook/", "X-Razorpay-Signature", "PAYOUT_WEBHOOK_SECRET"),
    "assessments": ("/api/assessments/webhook/", "X-Assessment-Signature", "ASSESSMENT_WEBHOOK_SECRET"),
    "sms": ("/api/notifications/sms/webhook/", "X-Sms-Signature", "SMS_WEBHOOK_SECRET"),
}
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (1, 5, 15)


def sign(body: str, secret: str) -> str:
    return hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def target_url(target: str) -> str:
    return f"{settings.SANDBOX_APP_BASE_URL.rstrip('/')}{WEBHOOK_TARGETS[target][0]}"


def signed_headers(delivery) -> dict:
    _, header, secret_setting = WEBHOOK_TARGETS[delivery.target]
    return {
        "Content-Type": "application/json",
        header: sign(delivery.body, getattr(settings, secret_setting)),
        "X-Razorpay-Event-Id": delivery.event_id,
    }
