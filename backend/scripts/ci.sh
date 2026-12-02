#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python}"
CI_SECRET_KEY="$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(64))')"
CI_JWT_KEYS="$("$PYTHON" -c 'from config.jwt_keys import generate_key_pair; print("|".join(key.replace(chr(10), chr(92) + "n") for key in generate_key_pair()))')"

echo "== ruff check"
"$PYTHON" -m ruff check .

echo "== ruff format --check"
"$PYTHON" -m ruff format --check .

echo "== makemigrations --check"
"$PYTHON" manage.py makemigrations --check --dry-run --settings=config.settings.test

echo "== pytest"
"$PYTHON" -m pytest

echo "== check --deploy (prod settings)"
SECRET_KEY="$CI_SECRET_KEY" \
ALLOWED_HOSTS="api.example.com" \
FRONTEND_ORIGIN="https://app.example.com" \
DATABASE_URL="${DATABASE_URL:-postgres://fmc:fmc@localhost:5432/fmc}" \
REDIS_URL="${REDIS_URL:-redis://localhost:6379}" \
ADMIN_URL="ci-console/" \
GOOGLE_CLIENT_ID="ci-client-id" \
DEVICE_SALT="ci-device-salt" \
PAYMENT_WEBHOOK_SECRET="ci-webhook-secret" \
ASSESSMENT_WEBHOOK_SECRET="ci-assessment-secret" \
PAYOUT_WEBHOOK_SECRET="ci-payout-secret" \
SMS_WEBHOOK_SECRET="ci-sms-secret" \
EVIDENCE_SIGNING_KEY="ci-evidence-key" \
JWT_PRIVATE_KEY="${CI_JWT_KEYS%%|*}" \
JWT_PUBLIC_KEY="${CI_JWT_KEYS##*|}" \
GRIEVANCE_OFFICER_NAME="CI Officer" \
GRIEVANCE_OFFICER_CONTACT="grievance@example.com" \
PRIVACY_NOTICE_URL="https://example.com/privacy" \
COMPANY_LEGAL_NAME="CI Pvt Ltd" \
COMPANY_GSTIN="24AAACF1234A1Z5" \
COMPANY_STATE_CODE="24" \
COMPANY_ADDRESS="Ahmedabad" \
CLAIM_CAP_PER_CLAIM='{"INSURED": 25000, "INSURED_PLUS": 100000}' \
CLAIM_CAP_PER_YEAR='{"INSURED": 50000, "INSURED_PLUS": 200000}' \
"$PYTHON" manage.py check --deploy --fail-level WARNING --settings=config.settings.prod

echo "== bandit"
"$PYTHON" -m bandit -q -c pyproject.toml -r apps config

echo "== pip-audit"
"$PYTHON" -m pip_audit -r requirements/prod.txt

echo "All checks passed."
