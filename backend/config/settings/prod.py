import os

from django.core.exceptions import ImproperlyConfigured

from .base import *

REQUIRED_ENV = [
    "SECRET_KEY",
    "ALLOWED_HOSTS",
    "FRONTEND_ORIGIN",
    "DATABASE_URL",
    "REDIS_URL",
    "ADMIN_URL",
    "GOOGLE_CLIENT_ID",
    "DEVICE_SALT",
    "PAYMENT_WEBHOOK_SECRET",
    "ASSESSMENT_WEBHOOK_SECRET",
    "PAYOUT_WEBHOOK_SECRET",
    "SMS_WEBHOOK_SECRET",
    "EVIDENCE_SIGNING_KEY",
    "JWT_PRIVATE_KEY",
    "JWT_PUBLIC_KEY",
    "GRIEVANCE_OFFICER_NAME",
    "GRIEVANCE_OFFICER_CONTACT",
    "PRIVACY_NOTICE_URL",
    "COMPANY_LEGAL_NAME",
    "COMPANY_GSTIN",
    "COMPANY_STATE_CODE",
    "COMPANY_ADDRESS",
    "CLAIM_CAP_PER_YEAR",
]

missing = [name for name in REQUIRED_ENV if not os.environ.get(name)]
if missing:
    raise ImproperlyConfigured(f"Missing required settings: {', '.join(missing)}")
if DEBUG:
    raise ImproperlyConfigured("DEBUG must be False in production.")
if ENABLE_SANDBOX:
    raise ImproperlyConfigured("ENABLE_SANDBOX must be False in production.")
if ENABLE_DEV_ENDPOINTS:
    raise ImproperlyConfigured("ENABLE_DEV_ENDPOINTS must be False in production.")
if not COOKIE_SECURE:
    raise ImproperlyConfigured("COOKIE_SECURE must be True in production.")
if not CLAIM_CAP_PER_CLAIM or not CLAIM_CAP_PER_YEAR or "CLAIM_CAP_PER_CLAIM" not in os.environ:
    raise ImproperlyConfigured("Set CLAIM_CAP_PER_CLAIM and CLAIM_CAP_PER_YEAR before launch.")
if USE_OBJECT_STORAGE and not (MEDIA_BUCKET and EVIDENCE_BUCKET):
    raise ImproperlyConfigured("Set MEDIA_BUCKET and EVIDENCE_BUCKET when USE_OBJECT_STORAGE is on.")
if WORKEZ_WEBHOOK_URL and not (WORKEZ_WEBHOOK_SECRET and WORKEZ_SERVICE_SECRET):
    raise ImproperlyConfigured(
        "Set WORKEZ_WEBHOOK_SECRET and WORKEZ_SERVICE_SECRET when Work-Ez is connected."
    )
if WORKEZ_WEBHOOK_URL and not WORKEZ_WEBHOOK_URL.startswith("https://"):
    raise ImproperlyConfigured("WORKEZ_WEBHOOK_URL must use https in production.")
for secret in (WORKEZ_WEBHOOK_SECRET, WORKEZ_SERVICE_SECRET):
    if secret and len(secret) < 32:
        raise ImproperlyConfigured("Work-Ez secrets must be at least 32 characters.")
if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("SECRET_KEY must be at least 50 characters in production.")

SECRET_KEY_FALLBACKS = env.list("SECRET_KEY_FALLBACKS", default=[])
SECURE_SSL_REDIRECT = True
