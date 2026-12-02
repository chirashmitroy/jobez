from apps.notifications.models import Category

DEFAULT_TEMPLATES = {
    "security.otp": (Category.SECURITY, "Your verification code", "Your code is ******"),
    "billing.subscription_active": (
        Category.BILLING,
        "Plan active",
        "Your $plan plan is active until $ends_at.",
    ),
    "billing.purchase_paid": (Category.BILLING, "Payment received", "We received your payment for $item."),
    "billing.payment_failed": (
        Category.BILLING,
        "Payment failed",
        "Your payment for $item did not go through.",
    ),
    "billing.duplicate_refund": (
        Category.BILLING,
        "Duplicate payment refunded",
        "We received a second payment of ₹$amount for the same order and are refunding it in full.",
    ),
    "billing.refund_processed": (
        Category.BILLING,
        "Refund processed",
        "Your refund of ₹$amount was processed.",
    ),
    "billing.chargeback": (
        Category.BILLING,
        "Payment disputed",
        "A chargeback was raised on your payment of ₹$amount. Your plan is paused.",
    ),
    "billing.renewal_reminder": (
        Category.BILLING,
        "Plan ending soon",
        "Your $plan plan ends in $days day(s). Renew to keep access.",
    ),
    "marketplace.new_application": (
        Category.MARKETPLACE,
        "New application",
        "$applicant applied to $project.",
    ),
    "marketplace.application_status": (
        Category.MARKETPLACE,
        "Application update",
        "Your application to $project is now $status.",
    ),
    "marketplace.saved_search_match": (
        Category.MARKETPLACE,
        "New project for you",
        "A new project matches your saved search $search: $project.",
    ),
    "marketplace.review_received": (Category.MARKETPLACE, "New review", "You received a review on $project."),
    "marketplace.project_held": (
        Category.MARKETPLACE,
        "Project under review",
        "$project is being reviewed by our team before it goes live.",
    ),
    "verification.credential_verified": (
        Category.VERIFICATION,
        "Credential verified",
        "$credential was verified.",
    ),
    "verification.credential_rejected": (
        Category.VERIFICATION,
        "Credential not verified",
        "We could not verify $credential.",
    ),
    "verification.assessment_result": (
        Category.VERIFICATION,
        "Assessment result",
        "Your $skill assessment result is ready.",
    ),
    "trust.strike_issued": (Category.SECURITY, "Account notice", "$message"),
    "trust.appeal_decided": (Category.SECURITY, "Appeal decided", "Your appeal was $outcome."),
    "trust.ban_cascade": (
        Category.SECURITY,
        "Safety notice",
        "An account you interacted with was removed for violating our rules. "
        "Never send money outside agreed terms. Contact support if you already paid.",
    ),
    "case.opened": (Category.CASE, "Case opened", "We opened case $number. We will keep you updated."),
    "case.dispute_opened": (
        Category.CASE,
        "A dispute was opened",
        "Case $number was opened about your engagement. Please add your side of the story.",
    ),
    "case.status": (Category.CASE, "Case update", "Case $number is now $status."),
    "case.decided": (Category.CASE, "Case decided", "Case $number was decided: $outcome."),
    "case.response_requested": (
        Category.CASE,
        "Your response is needed",
        "Please respond to case $number within $hours hours.",
    ),
    "case.evidence_requested": (
        Category.CASE,
        "Evidence requested",
        "For case $number please add: $what by $due.",
    ),
    "case.payout_paid": (Category.CASE, "Payout sent", "We paid ₹$amount for claim $number."),
    "case.payout_failed": (
        Category.CASE,
        "Payout failed",
        "The payout for claim $number failed. Please check your details.",
    ),
    "privacy.export_ready": (
        Category.PRIVACY,
        "Your data is ready",
        "Your data export is ready to download for 7 days.",
    ),
    "privacy.request_update": (
        Category.PRIVACY,
        "Privacy request update",
        "Your $kind request is now $status.",
    ),
    "privacy.breach_notice": (Category.PRIVACY, "Important: a data incident", "$description"),
    "privacy.inactive_warning": (
        Category.PRIVACY,
        "Your account will be closed",
        "Your account has been inactive. Sign in within $days days to keep it.",
    ),
    "chat.new_message": (Category.CHAT, "New message", "$sender sent you a message."),
}


SMS_TEMPLATES = {"security.otp"}
MANDATORY_CATEGORIES = {Category.SECURITY, Category.BILLING, Category.CASE, Category.PRIVACY}
EXTRA_TEMPLATES = {
    "announcement.broadcast": (Category.ANNOUNCEMENT, "$title", "$body"),
}


def channels_for(key: str) -> list:
    channels = ["IN_APP", "REALTIME"]
    if key in SMS_TEMPLATES:
        channels.append("SMS")
    return channels


def ensure_default_templates(template_model) -> None:
    for key, (category, title, body) in {**DEFAULT_TEMPLATES, **EXTRA_TEMPLATES}.items():
        template_model.objects.get_or_create(
            key=key,
            defaults={
                "category": category,
                "title_template": title,
                "body_template": body,
                "channels": channels_for(key),
                "is_mandatory": category in MANDATORY_CATEGORIES,
            },
        )
