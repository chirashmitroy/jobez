from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import environ
from celery.schedules import crontab

from config.jwt_keys import pem_from_env

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()

SECRET_KEY = env.str("SECRET_KEY", default="")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

FRONTEND_ORIGIN = env.str("FRONTEND_ORIGIN", default="http://localhost:3000")
ENABLE_DEV_ENDPOINTS = env.bool("ENABLE_DEV_ENDPOINTS", default=False)
ENABLE_SANDBOX = env.bool("ENABLE_SANDBOX", default=False)
SANDBOX_BASE_URL = env.str("SANDBOX_BASE_URL", default="http://localhost:8000")
SANDBOX_APP_BASE_URL = env.str("SANDBOX_APP_BASE_URL", default="http://localhost:8000")
SANDBOX_KEY_ID = env.str("SANDBOX_KEY_ID", default="rzp_sandbox_key")
SANDBOX_KEY_SECRET = env.str("SANDBOX_KEY_SECRET", default="local-sandbox-secret")
NUM_PROXIES = env.int("NUM_PROXIES", default=0)
ADMIN_URL = env.str("ADMIN_URL", default="staff-console/")
GOOGLE_CLIENT_ID = env.str("GOOGLE_CLIENT_ID", default="local-google-client-id")
DEVICE_SALT = env.str("DEVICE_SALT", default="local-device-salt")

SMS_PROVIDER_CLASS = env.str("SMS_PROVIDER_CLASS", default="apps.core.sms.SandboxSmsProvider")
KYC_PROVIDER_CLASS = env.str("KYC_PROVIDER_CLASS", default="apps.users.providers.SandboxKycProvider")
GSTIN_PROVIDER_CLASS = env.str("GSTIN_PROVIDER_CLASS", default="apps.users.providers.SandboxGstinProvider")
CAPTCHA_VERIFIER_CLASS = env.str("CAPTCHA_VERIFIER_CLASS", default="apps.core.captcha.DummyCaptchaVerifier")

PAYMENT_GATEWAY_CLASS = env.str("PAYMENT_GATEWAY_CLASS", default="apps.billing.gateways.SandboxGateway")
PAYMENT_WEBHOOK_SECRET = env.str("PAYMENT_WEBHOOK_SECRET", default="local-payment-webhook-secret")
PAYOUT_WEBHOOK_SECRET = env.str("PAYOUT_WEBHOOK_SECRET", default="local-payout-webhook-secret")
SMS_WEBHOOK_SECRET = env.str("SMS_WEBHOOK_SECRET", default="local-sms-webhook-secret")
COMPANY_LEGAL_NAME = env.str("COMPANY_LEGAL_NAME", default="JobEz Private Limited")
COMPANY_GSTIN = env.str("COMPANY_GSTIN", default="24AAACF1234A1Z5")
COMPANY_STATE_CODE = env.str("COMPANY_STATE_CODE", default="24")
COMPANY_ADDRESS = env.str("COMPANY_ADDRESS", default="Ahmedabad, Gujarat")
GST_RATE_PERCENT = env.int("GST_RATE_PERCENT", default=18)
SAC_CODE = env.str("SAC_CODE", default="998314")
PRICES_INCLUDE_GST = env.bool("PRICES_INCLUDE_GST", default=True)
REFUND_COOLING_OFF_DAYS = env.int("REFUND_COOLING_OFF_DAYS", default=7)
REFUND_FEE_PERCENT = env.int("REFUND_FEE_PERCENT", default=10)
GRACE_DAYS = env.int("GRACE_DAYS", default=3)
INCONCLUSIVE_REFUND_PERCENT = env.int("INCONCLUSIVE_REFUND_PERCENT", default=50)
NO_REFUND_ON_FRAUD_BAN = env.bool("NO_REFUND_ON_FRAUD_BAN", default=True)
GUARANTEE_RESERVE_PERCENT = env.int("GUARANTEE_RESERVE_PERCENT", default=15)
GUARANTEE_RESERVE_MIN_BALANCE = Decimal(env.str("GUARANTEE_RESERVE_MIN_BALANCE", default="100000.00"))
GUARANTEE_TERMS_URL = env.str("GUARANTEE_TERMS_URL", default="https://example.com/fmc-protection-guarantee")
VERIFICATION_PRICE = Decimal(env.str("VERIFICATION_PRICE", default="999.00"))
ASSESSMENT_PRICE = Decimal(env.str("ASSESSMENT_PRICE", default="499.00"))

TRUST_RAMP_LIMITS = {
    "apply": {"NEW": 5, "ESTABLISHED": 15, "TRUSTED": 50, "RESTRICTED": 0},
    "post": {"NEW": 1, "ESTABLISHED": 5, "TRUSTED": 20, "RESTRICTED": 0},
    "new_conversation": {"NEW": 5, "ESTABLISHED": 20, "TRUSTED": 100, "RESTRICTED": 0},
    "message_with_link": {"NEW": 2, "ESTABLISHED": 10, "TRUSTED": 50, "RESTRICTED": 0},
    "attachment": {"NEW": 3, "ESTABLISHED": 10, "TRUSTED": 50, "RESTRICTED": 0},
}
TRUST_RISK_POINTS = {
    "contact": 25,
    "contact_after_acceptance": 5,
    "link_from_new": 10,
    "low_quote": 15,
    "duplicate": 30,
    "new_account_multiplier": 1.2,
}
CHAT_SAFETY_WARNING = env.str(
    "CHAT_SAFETY_WARNING",
    default="Never pay outside agreed terms, never share OTPs, and report suspicious requests.",
)

CREDENTIAL_PROVIDER_CLASS = env.str(
    "CREDENTIAL_PROVIDER_CLASS", default="apps.verification.providers.SandboxDigiLockerProvider"
)
ASSESSMENT_PROVIDER_CLASS = env.str(
    "ASSESSMENT_PROVIDER_CLASS", default="apps.verification.providers.SandboxAssessmentProvider"
)
ASSESSMENT_WEBHOOK_SECRET = env.str("ASSESSMENT_WEBHOOK_SECRET", default="local-assessment-webhook-secret")
ASSESSMENT_VALID_DAYS = env.int("ASSESSMENT_VALID_DAYS", default=450)
FMC_VERIFIED_STATEMENT = env.str(
    "FMC_VERIFIED_STATEMENT",
    default="Verified by JobEz staff against the issuer or past client.",
)

DISPUTE_WINDOW_DAYS = env.int("DISPUTE_WINDOW_DAYS", default=60)
DISPUTE_RESPONSE_HOURS = env.int("DISPUTE_RESPONSE_HOURS", default=72)
CASE_SLA_HOURS = {"CRITICAL": 4, "HIGH": 24, "NORMAL": 72, "LOW": 168}
CASE_APPEAL_DAYS = 7
HIGH_AMOUNT_THRESHOLD = Decimal(env.str("HIGH_AMOUNT_THRESHOLD", default="50000"))
CLAIM_WINDOW_DAYS = env.int("CLAIM_WINDOW_DAYS", default=30)
CYBERCELL_REQUIRED_AMOUNT = Decimal(env.str("CYBERCELL_REQUIRED_AMOUNT", default="10000"))
CLAIM_CAP_PER_CLAIM = env.json("CLAIM_CAP_PER_CLAIM", default={"INSURED": 25000, "INSURED_PLUS": 100000})
CLAIM_CAP_PER_YEAR = env.json("CLAIM_CAP_PER_YEAR", default={"INSURED": 50000, "INSURED_PLUS": 200000})
CLAIM_MIN_PERCENT = env.int("CLAIM_MIN_PERCENT", default=40)
CLAIM_MAX_PERCENT = env.int("CLAIM_MAX_PERCENT", default=100)
CLAIM_SECOND_APPROVAL_AMOUNT = Decimal(env.str("CLAIM_SECOND_APPROVAL_AMOUNT", default="25000"))
PAYOUT_PROVIDER_CLASS = env.str(
    "PAYOUT_PROVIDER_CLASS", default="apps.billing.gateways.SandboxPayoutProvider"
)
PAYOUTS_PAUSED = env.bool("PAYOUTS_PAUSED", default=False)
FILE_SCANNER_CLASS = env.str("FILE_SCANNER_CLASS", default="apps.core.scanning.ClamAVScanner")
CLAMAV_HOST = env.str("CLAMAV_HOST", default="clamav")
CLAMAV_PORT = env.int("CLAMAV_PORT", default=3310)
JWT_PRIVATE_KEY = pem_from_env(env.str("JWT_PRIVATE_KEY", default=""))
JWT_PUBLIC_KEY = pem_from_env(env.str("JWT_PUBLIC_KEY", default=""))
JWT_KEY_ID = env.str("JWT_KEY_ID", default="")
JWT_PREVIOUS_PUBLIC_KEY = pem_from_env(env.str("JWT_PREVIOUS_PUBLIC_KEY", default=""))
JWT_PREVIOUS_KEY_ID = env.str("JWT_PREVIOUS_KEY_ID", default="")
JWT_PREVIOUS_KEY_UNTIL = env.str("JWT_PREVIOUS_KEY_UNTIL", default="")
JWT_ISSUER = "fmc"
JWT_AUDIENCE = ("fmc", "workez")
EVIDENCE_SIGNING_KEY = env.str("EVIDENCE_SIGNING_KEY", default="local-evidence-signing-key")
CYBERCELL_ACCESS_DAYS = env.int("CYBERCELL_ACCESS_DAYS", default=180)
DATA_REQUEST_SLA_DAYS = env.int("DATA_REQUEST_SLA_DAYS", default=30)
GRIEVANCE_SLA_DAYS = env.int("GRIEVANCE_SLA_DAYS", default=30)
ERASURE_GRACE_DAYS = env.int("ERASURE_GRACE_DAYS", default=30)
POST_CASE_HOLD_DAYS = env.int("POST_CASE_HOLD_DAYS", default=180)
FINANCIAL_RETENTION_YEARS = env.int("FINANCIAL_RETENTION_YEARS", default=8)
EXPORT_LINK_DAYS = 7
EXPORT_INTERVAL_DAYS = 30
REAUTH_MINUTES = 10
GRIEVANCE_OFFICER_NAME = env.str("GRIEVANCE_OFFICER_NAME", default="Grievance Officer (local)")
GRIEVANCE_OFFICER_CONTACT = env.str("GRIEVANCE_OFFICER_CONTACT", default="grievance@localhost")
PRIVACY_NOTICE_URL = env.str("PRIVACY_NOTICE_URL", default="http://localhost:3000/privacy")
NOTIFICATION_RETENTION_DAYS = env.int("NOTIFICATION_RETENTION_DAYS", default=365)
NEW_PROJECT_DAYS = env.int("NEW_PROJECT_DAYS", default=3)
RECOMMENDED_FEED_SOURCE = "apps.ranking.selectors.recommended_feed"

SESSION_STATUS_SOURCES = [
    "apps.users.selectors.own_session_status",
    "apps.billing.selectors.billing_session_status",
    "apps.privacy.selectors.privacy_session_status",
]
REQUEST_GATES = ["apps.privacy.gates.privacy_gate"]
INACTIVE_SIGN_IN_HANDLERS = ["apps.privacy.services.erasure.reopen_for_cancellation"]

INSTALLED_APPS = [
    "apps.console.admin_config.ConsoleAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "drf_spectacular",
    "axes",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "apps.core",
    "apps.users",
    "apps.notifications",
    "apps.billing",
    "apps.trust",
    "apps.market",
    "apps.verification",
    "apps.interactions",
    "apps.ranking",
    "apps.chat",
    "apps.cases",
    "apps.privacy",
    "apps.workez_bridge",
    "apps.console",
    "apps.sandbox",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.RequestIdMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "apps.console.middleware.ConsoleSessionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

AUTH_USER_MODEL = "users.Account"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

DATABASES = {"default": env.db("DATABASE_URL", default="postgres://fmc:fmc@localhost:5432/fmc")}
DATABASES["default"]["CONN_MAX_AGE"] = 60
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
USE_PGBOUNCER = env.bool("USE_PGBOUNCER", default=False)
if USE_PGBOUNCER:
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True

REDIS_URL = env.str("REDIS_URL", default="redis://localhost:6379").rstrip("/")
REDIS_CACHE_URL = f"{REDIS_URL}/0"
REDIS_BROKER_URL = f"{REDIS_URL}/1"
REDIS_CHANNELS_URL = f"{REDIS_URL}/2"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_CACHE_URL,
    }
}

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [REDIS_CHANNELS_URL]},
    }
}

CELERY_BROKER_URL = REDIS_BROKER_URL
CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 3600}
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "Asia/Kolkata"
CELERY_BEAT_SCHEDULE = {
    "detect-shared-devices": {
        "task": "apps.trust.tasks.detect_shared_devices_task",
        "schedule": crontab(minute=5),
    },
    "reconcile-pending-payments": {
        "task": "apps.billing.tasks.reconcile_pending_payments_task",
        "schedule": crontab(minute="*/10"),
    },
    "expire-abandoned-checkouts": {
        "task": "apps.billing.tasks.expire_abandoned_checkouts_task",
        "schedule": crontab(minute=20),
    },
    "renewal-reminders": {
        "task": "apps.billing.tasks.renewal_reminders_task",
        "schedule": crontab(hour=9, minute=0),
    },
    "case-sla-watch": {"task": "apps.cases.tasks.case_sla_watch", "schedule": crontab(minute="*/15")},
    "release-expired-legal-holds": {
        "task": "apps.privacy.tasks.release_expired_legal_holds",
        "schedule": crontab(hour=4, minute=30),
    },
    "run-due-erasures": {
        "task": "apps.privacy.tasks.run_due_erasures",
        "schedule": crontab(hour=4, minute=45),
    },
    "apply-retention": {
        "task": "apps.privacy.tasks.apply_retention_task",
        "schedule": crontab(hour=4, minute=0),
    },
    "purge-export-files": {
        "task": "apps.privacy.tasks.purge_export_files",
        "schedule": crontab(hour=3, minute=40),
    },
    "expire-cybercell-access": {
        "task": "apps.cases.tasks.expire_cybercell_access",
        "schedule": crontab(minute=25),
    },
    "verify-audit-chain": {
        "task": "apps.core.tasks.verify_audit_chain_task",
        "schedule": crontab(hour=5, minute=0),
    },
    "scan-pending-case-evidence": {
        "task": "apps.cases.scan_tasks.scan_pending_case_evidence",
        "schedule": crontab(minute=15),
    },
    "scan-pending-attachments": {
        "task": "apps.chat.scan_tasks.scan_pending_attachments",
        "schedule": crontab(minute=20),
    },
    "scan-pending-documents": {
        "task": "apps.verification.scan_tasks.scan_pending_documents",
        "schedule": crontab(minute=35),
    },
    "beat-heartbeat": {
        "task": "apps.core.tasks.beat_heartbeat",
        "schedule": crontab(minute="*/5"),
    },
    "send-waiting-payouts": {
        "task": "apps.cases.tasks.send_waiting_payouts",
        "schedule": crontab(minute="*/30"),
    },
    "send-due-broadcasts": {
        "task": "apps.notifications.tasks.send_due_broadcasts_task",
        "schedule": crontab(minute="*/5"),
    },
    "expire-strikes": {"task": "apps.trust.tasks.expire_strikes_task", "schedule": crontab(minute=10)},
    "recompute-profile-stats": {
        "task": "apps.ranking.tasks.recompute_profile_stats_task",
        "schedule": crontab(hour=2, minute=0),
    },
    "refresh-platform-mean-rating": {
        "task": "apps.ranking.tasks.refresh_platform_mean_rating_task",
        "schedule": crontab(hour=2, minute=30),
    },
    "detect-review-rings": {
        "task": "apps.ranking.tasks.detect_review_rings_task",
        "schedule": crontab(hour=3, minute=0),
    },
    "announce-workez-expiries": {
        "task": "apps.workez_bridge.tasks.announce_expiries_task",
        "schedule": crontab(minute="*/5"),
    },
    "redeliver-workez-events": {
        "task": "apps.workez_bridge.tasks.redeliver_events_task",
        "schedule": crontab(minute="*/15"),
    },
}

LANGUAGE_CODE = "en-in"
TIME_ZONE = env.str("TIME_ZONE", default="Asia/Kolkata")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "media"
PRIVATE_MEDIA_ROOT = env.str("PRIVATE_MEDIA_ROOT", default=str(BASE_DIR / "media" / "private"))
USE_OBJECT_STORAGE = env.bool("USE_OBJECT_STORAGE", default=False)
MEDIA_BUCKET = env.str("MEDIA_BUCKET", default="")
EVIDENCE_BUCKET = env.str("EVIDENCE_BUCKET", default="")
AWS_S3_REGION_NAME = env.str("AWS_S3_REGION_NAME", default="ap-south-1")
AWS_S3_ENDPOINT_URL = env.str("AWS_S3_ENDPOINT_URL", default="") or None
PRESIGNED_URL_SECONDS = 5 * 60
if USE_OBJECT_STORAGE:
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {"bucket_name": MEDIA_BUCKET, "default_acl": "private", "file_overwrite": False},
        },
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }

MAX_UPLOAD_MB = env.int("MAX_UPLOAD_MB", default=10)
DATA_UPLOAD_MAX_MEMORY_SIZE = 2621440
DATA_UPLOAD_MAX_NUMBER_FIELDS = 200
FILE_UPLOAD_MAX_MEMORY_SIZE = 2621440

COOKIE_SECURE = env.bool("COOKIE_SECURE", default=True)
COOKIE_SAMESITE = env.str("COOKIE_SAMESITE", default="Lax")
COOKIE_DOMAIN = env.str("COOKIE_DOMAIN", default=None)
PARENT_COOKIE_DOMAIN = env.str("PARENT_COOKIE_DOMAIN", default=None) or COOKIE_DOMAIN

SESSION_COOKIE_SECURE = COOKIE_SECURE
SESSION_COOKIE_AGE = 8 * 60 * 60
LOGIN_REDIRECT_URL = f"/{ADMIN_URL}"
CONSOLE_IDLE_SECONDS = 30 * 60
CONSOLE_ABSOLUTE_SECONDS = 8 * 60 * 60
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = COOKIE_SAMESITE
CSRF_COOKIE_SECURE = COOKIE_SECURE
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = COOKIE_SAMESITE
CSRF_COOKIE_DOMAIN = PARENT_COOKIE_DOMAIN
CSRF_TRUSTED_ORIGINS = [FRONTEND_ORIGIN]

CORS_ALLOWED_ORIGINS = [FRONTEND_ORIGIN]
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    "accept",
    "content-type",
    "x-csrftoken",
    "x-device-id",
    "x-request-id",
]

SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 1
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_USERNAME_FORM_FIELD = "username"
AXES_IPWARE_PROXY_COUNT = NUM_PROXIES

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.core.authentication.CookieJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.permissions.IsActiveAccount"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "30/min",
        "user": "120/min",
        "auth": "10/min",
        "otp_send": "5/hour",
        "otp_verify": "10/hour",
        "apply": "30/hour",
        "message": "60/min",
        "upload": "20/hour",
        "report": "10/day",
        "webhook": "300/min",
        "case_open": "3/week",
        "case_evidence": "30/day",
        "data_request": "5/day",
        "refund_request": "3/day",
        "coupon_check": "20/hour",
    },
    "NUM_PROXIES": NUM_PROXIES,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
    "AUTH_HEADER_TYPES": (),
    "AUTH_TOKEN_CLASSES": ("apps.core.jwt.FmcAccessToken",),
}

SILENCED_SYSTEM_CHECKS = ["drf_spectacular.W001", "drf_spectacular.W002"]

SPECTACULAR_SETTINGS = {
    "TITLE": "JobEz API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "apps.core.logging.JsonFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.request": {"level": "ERROR"},
        "django.server": {"level": "WARNING"},
        "weasyprint": {"level": "WARNING"},
        "fontTools": {"level": "WARNING"},
    },
}

WORKEZ_BASE_URL = env.str("WORKEZ_BASE_URL", default="")
WORKEZ_WEBHOOK_URL = env.str("WORKEZ_WEBHOOK_URL", default="")
WORKEZ_WEBHOOK_SECRET = env.str("WORKEZ_WEBHOOK_SECRET", default="")
WORKEZ_SERVICE_SECRET = env.str("WORKEZ_SERVICE_SECRET", default="")
WORKEZ_SIGNATURE_MAX_AGE_SECONDS = 60
INTERNAL_NETWORKS = env.list("INTERNAL_NETWORKS", default=["127.0.0.1/32", "::1/128"])
WORKEZ_SEAT_PRICE_MONTHLY = Decimal(env.str("WORKEZ_SEAT_PRICE_MONTHLY", default="299.00"))
WORKEZ_SPACE_PRICE_MONTHLY = Decimal(env.str("WORKEZ_SPACE_PRICE_MONTHLY", default="499.00"))
WORKEZ_PLUGIN_TIERS = ("EXTEND", "SMALL", "MEDIUM", "LARGE", "CHANGE_MINOR", "CHANGE_MAJOR")
