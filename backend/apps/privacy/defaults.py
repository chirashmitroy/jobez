from django.utils import timezone

FIRST_NOTICE_VERSION = "2026-01"

DEFAULT_RETENTION_RULES = [
    ("inactive_account", "Accounts with no sign-in and no plan", 3 * 365, "ANONYMISE"),
    ("chat_messages", "Messages in conversations with no activity", 2 * 365, "DELETE"),
    ("notifications", "Notifications", 365, "DELETE"),
    ("risk_assessments", "ALLOW results (HOLD and BLOCK kept 2 years)", 180, "DELETE"),
    ("device_sightings", "Device and IP hashes", 365, "DELETE"),
    ("security_logs", "Application and access logs (kept by the log platform)", 365, "DELETE"),
    ("ranking_events", "Ranking event log", 2 * 365, "DELETE"),
    ("financial", "Invoices, credit notes, payments, ledger", 8 * 365, "ANONYMISE"),
    ("case_files", "Case data after closure", 8 * 365, "ANONYMISE"),
    ("data_export_files", "Data export archives", 7, "DELETE"),
]


def ensure_privacy_defaults(notice_model, rule_model, notice_url: str) -> None:
    for key, description, keep_days, action in DEFAULT_RETENTION_RULES:
        rule_model.objects.get_or_create(
            key=key, defaults={"description": description, "keep_days": keep_days, "action": action}
        )
    if not notice_model.objects.exists():
        notice_model.objects.create(
            version=FIRST_NOTICE_VERSION,
            url=notice_url,
            summary="How JobEz collects and uses your personal data.",
            effective_at=timezone.now(),
            is_current=True,
        )
