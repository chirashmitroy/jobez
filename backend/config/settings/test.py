from config.jwt_keys import generate_key_pair

from .base import *

DEBUG = False
SECRET_KEY = "test-only-insecure-key-0123456789abcdefghijklmnop"
JWT_PRIVATE_KEY, JWT_PUBLIC_KEY = generate_key_pair()
ALLOWED_HOSTS = ["testserver", "localhost"]
ENABLE_DEV_ENDPOINTS = False
ENABLE_SANDBOX = True

SECURE_SSL_REDIRECT = False

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"null": {"class": "logging.NullHandler"}},
    "root": {"handlers": ["null"], "level": "WARNING"},
}

PRIVATE_MEDIA_ROOT = str(BASE_DIR / ".test-media")

SMS_PROVIDER_CLASS = "apps.core.sms.DummySmsProvider"
KYC_PROVIDER_CLASS = "apps.users.providers.DummyKycProvider"
GSTIN_PROVIDER_CLASS = "apps.users.providers.DummyGstinProvider"
PAYMENT_GATEWAY_CLASS = "apps.billing.gateways.DummyGateway"
CREDENTIAL_PROVIDER_CLASS = "apps.verification.providers.DummyCredentialProvider"
ASSESSMENT_PROVIDER_CLASS = "apps.verification.providers.DummyAssessmentProvider"
PAYOUT_PROVIDER_CLASS = "apps.billing.gateways.DummyPayoutProvider"

FILE_SCANNER_CLASS = "apps.core.scanning.DummyFileScanner"
