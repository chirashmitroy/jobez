import os
import subprocess
import sys
from pathlib import Path

from config.jwt_keys import generate_key_pair

PROJECT_DIR = Path(__file__).resolve().parents[3]
PRIVATE_PEM, PUBLIC_PEM = generate_key_pair()

PROD_ENV = {
    "SECRET_KEY": "x" * 60,
    "ALLOWED_HOSTS": "api.example.com",
    "FRONTEND_ORIGIN": "https://app.example.com",
    "DATABASE_URL": "postgres://fmc:fmc@localhost:5432/fmc",
    "REDIS_URL": "redis://localhost:6379",
    "ADMIN_URL": "console-x/",
    "GOOGLE_CLIENT_ID": "client",
    "DEVICE_SALT": "salt",
    "PAYMENT_WEBHOOK_SECRET": "whsec",
    "ASSESSMENT_WEBHOOK_SECRET": "asec",
    "PAYOUT_WEBHOOK_SECRET": "psec",
    "SMS_WEBHOOK_SECRET": "ssec",
    "EVIDENCE_SIGNING_KEY": "esec",
    "JWT_PRIVATE_KEY": PRIVATE_PEM,
    "JWT_PUBLIC_KEY": PUBLIC_PEM,
    "GRIEVANCE_OFFICER_NAME": "Officer",
    "GRIEVANCE_OFFICER_CONTACT": "g@example.com",
    "PRIVACY_NOTICE_URL": "https://example.com/privacy",
    "COMPANY_LEGAL_NAME": "Test Pvt Ltd",
    "COMPANY_GSTIN": "24AAACF1234A1Z5",
    "COMPANY_STATE_CODE": "24",
    "COMPANY_ADDRESS": "Ahmedabad",
    "CLAIM_CAP_PER_CLAIM": '{"INSURED": 25000, "INSURED_PLUS": 100000}',
    "CLAIM_CAP_PER_YEAR": '{"INSURED": 50000, "INSURED_PLUS": 200000}',
}


def load_prod_settings(overrides):
    environment = {"PATH": os.environ.get("PATH", ""), **PROD_ENV, **overrides}
    environment = {key: value for key, value in environment.items() if value is not None}
    return subprocess.run(
        [sys.executable, "-c", "import config.settings.prod"],
        cwd=PROJECT_DIR,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def test_prod_settings_load_with_required_values():
    assert load_prod_settings({}).returncode == 0


def test_prod_settings_refuse_sandbox():
    result = load_prod_settings({"ENABLE_SANDBOX": "true"})

    assert result.returncode != 0
    assert "ENABLE_SANDBOX must be False" in result.stderr


def test_prod_settings_refuse_debug():
    result = load_prod_settings({"DEBUG": "true"})

    assert "DEBUG must be False" in result.stderr


def test_prod_settings_refuse_dev_endpoints():
    result = load_prod_settings({"ENABLE_DEV_ENDPOINTS": "true"})

    assert "ENABLE_DEV_ENDPOINTS must be False" in result.stderr


def test_prod_settings_refuse_insecure_cookies():
    result = load_prod_settings({"COOKIE_SECURE": "false"})

    assert "COOKIE_SECURE must be True" in result.stderr


def test_prod_settings_refuse_missing_secret_key():
    result = load_prod_settings({"SECRET_KEY": None})

    assert "Missing required settings: SECRET_KEY" in result.stderr


def test_prod_settings_refuse_short_secret_key():
    result = load_prod_settings({"SECRET_KEY": "short"})

    assert "SECRET_KEY must be at least 50 characters" in result.stderr


def test_prod_settings_refuse_missing_claim_caps():
    result = load_prod_settings({"CLAIM_CAP_PER_CLAIM": None})

    assert "CLAIM_CAP_PER_CLAIM" in result.stderr


def test_prod_settings_need_workez_secrets_when_connected():
    result = load_prod_settings({"WORKEZ_WEBHOOK_URL": "https://workez.example.in/api/hooks/fmc/"})

    assert result.returncode != 0
    assert "WORKEZ_WEBHOOK_SECRET" in result.stderr


def test_prod_settings_refuse_plain_http_workez_webhooks():
    result = load_prod_settings(
        {
            "WORKEZ_WEBHOOK_URL": "http://workez.example.in/api/hooks/fmc/",
            "WORKEZ_WEBHOOK_SECRET": "w" * 40,
            "WORKEZ_SERVICE_SECRET": "s" * 40,
        }
    )

    assert result.returncode != 0
    assert "must use https" in result.stderr


def test_prod_settings_refuse_short_workez_secrets():
    result = load_prod_settings(
        {
            "WORKEZ_WEBHOOK_URL": "https://workez.example.in/api/hooks/fmc/",
            "WORKEZ_WEBHOOK_SECRET": "short",
            "WORKEZ_SERVICE_SECRET": "s" * 40,
        }
    )

    assert result.returncode != 0
    assert "at least 32 characters" in result.stderr
