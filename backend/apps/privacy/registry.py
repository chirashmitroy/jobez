from django.conf import settings

from apps.billing.models import BillingProfile, CreditNote, Invoice, Payment, Product, Subscription
from apps.cases.models import Case, CaseStatement
from apps.chat.models import Message
from apps.interactions.models import Application, Review
from apps.market.models import ProfileSkill, Project, SavedSearch
from apps.notifications.models import Notification, NotificationPreference
from apps.privacy.models import ConsentRecord, DataRequest, Nominee
from apps.trust.models import DeviceSighting, Report, Strike
from apps.users.models import PortfolioItem, Profile, WorkArea
from apps.verification.models import Credential


def identity(profile):
    data = Profile.objects.filter(pk=profile.pk).values(
        "first_name",
        "last_name",
        "bio",
        "company_name",
        "work_mode",
        "phone",
        "phone_verified_at",
        "kyc_status",
        "kyc_verified_at",
        "kyc_verified_name",
        "gstin",
        "standing",
        "created_at",
    )[0]
    return {**data, "email": profile.account.email}


def location(profile):
    return list(
        WorkArea.objects.filter(profile=profile).values(
            "label", "locality__name", "latitude", "longitude", "radius_km"
        )
    )


def professional(profile):
    return {
        "skills": list(
            ProfileSkill.objects.filter(profile=profile).values(
                "skill__name", "years_experience", "platform_verified"
            )
        ),
        "portfolio": list(
            PortfolioItem.objects.filter(profile=profile).values("title", "url", "description")
        ),
    }


def verification(profile):
    return list(
        Credential.objects.filter(profile=profile).values(
            "kind", "title", "issuer", "year", "reference_contact", "link", "level", "badge"
        )
    )


def marketplace(profile):
    return {
        "projects": list(
            Project.objects.filter(owner=profile).values("title", "description", "payment_amount", "status")
        ),
        "applications": list(
            Application.objects.filter(applicant=profile).values(
                "project__title", "status", "cover_note", "quoted_amount"
            )
        ),
        "reviews_written": list(
            Review.objects.filter(reviewer=profile).values("project__title", "rating", "comment")
        ),
        "reviews_received": list(
            Review.objects.filter(reviewee=profile).values("project__title", "rating", "comment")
        ),
        "saved_searches": list(SavedSearch.objects.filter(profile=profile).values("name", "query", "notify")),
    }


def communications(profile):
    return list(
        Message.objects.filter(sender=profile).values(
            "conversation_id", "body", "attachment_name", "created_at"
        )
    )


def workez_export_links(profile):
    refs = (
        Subscription.objects.filter(profile=profile, plan__product=Product.WORKEZ)
        .exclude(status__in=[Subscription.Status.PENDING, Subscription.Status.FAILED])
        .values_list("workspace_ref", flat=True)
        .distinct()
        .order_by("workspace_ref")
    )
    base = settings.WORKEZ_BASE_URL.rstrip("/")
    if not base:
        return []
    return [{"workspace_ref": ref, "export_url": f"{base}/w/{ref}/privacy/export"} for ref in refs]


def billing(profile):
    return {
        "billing_profile": list(
            BillingProfile.objects.filter(profile=profile).values(
                "legal_name", "address_line", "city", "state_code", "pincode", "gstin"
            )
        ),
        "subscriptions": list(
            Subscription.objects.filter(profile=profile).values(
                "plan__tier", "status", "starts_at", "ends_at", "workspace_ref"
            )
        ),
        "workez_workspaces": workez_export_links(profile),
        "payments": list(Payment.objects.filter(profile=profile).values("amount", "status", "captured_at")),
        "invoices": list(Invoice.objects.filter(profile=profile).values("number", "total", "issued_at")),
        "credit_notes": list(
            CreditNote.objects.filter(invoice__profile=profile).values("number", "total", "issued_at")
        ),
    }


def trust(profile):
    return {
        "strikes": list(
            Strike.objects.filter(profile=profile).values("level", "reason", "created_at", "expires_at")
        ),
        "reports_made": list(
            Report.objects.filter(reporter=profile).values("reason", "status", "created_at")
        ),
        "devices_seen": DeviceSighting.objects.filter(profile=profile).count(),
    }


def notifications(profile):
    return {
        "notifications": list(
            Notification.objects.filter(recipient=profile).values("title", "body", "created_at")
        ),
        "preferences": list(
            NotificationPreference.objects.filter(profile=profile).values(
                "category", "in_app", "realtime", "sms"
            )
        ),
    }


def privacy(profile):
    return {
        "consents": list(
            ConsentRecord.objects.filter(profile=profile).values("purpose", "notice_version", "granted", "at")
        ),
        "requests": list(DataRequest.objects.filter(profile=profile).values("kind", "status", "created_at")),
        "nominee": list(Nominee.objects.filter(profile=profile).values("name", "relation", "contact")),
    }


def cases(profile):
    return {
        "cases": list(
            Case.objects.filter(complainant=profile).values("number", "kind", "status", "summary", "outcome")
        ),
        "statements": list(
            CaseStatement.objects.filter(author=profile.account, visibility="PARTIES").values(
                "case__number", "body"
            )
        ),
    }


REGISTRY = [
    {
        "category": "identity",
        "models": ["users.Account.email", "users.Profile"],
        "purpose": "Account and sign-in",
        "legal_basis": "CONSENT",
        "retention": "inactive_account",
        "export": identity,
    },
    {
        "category": "location",
        "models": ["users.WorkArea"],
        "purpose": "Work areas and near-me",
        "legal_basis": "CONSENT",
        "retention": "inactive_account",
        "export": location,
    },
    {
        "category": "professional",
        "models": ["market.ProfileSkill", "users.PortfolioItem"],
        "purpose": "Marketplace profile",
        "legal_basis": "CONSENT",
        "retention": "inactive_account",
        "export": professional,
    },
    {
        "category": "verification",
        "models": ["verification.Credential"],
        "purpose": "Verified credentials",
        "legal_basis": "CONSENT",
        "retention": "inactive_account",
        "export": verification,
    },
    {
        "category": "marketplace",
        "models": ["market.Project", "interactions.Application", "interactions.Review"],
        "purpose": "Projects, applications and reviews",
        "legal_basis": "CONSENT",
        "retention": "inactive_account",
        "export": marketplace,
    },
    {
        "category": "communications",
        "models": ["chat.Message"],
        "purpose": "Chat between users",
        "legal_basis": "CONSENT",
        "retention": "chat_messages",
        "export": communications,
    },
    {
        "category": "billing",
        "models": ["billing.*"],
        "purpose": "Plans, payments and tax invoices",
        "legal_basis": "LEGAL_OBLIGATION",
        "retention": "financial",
        "export": billing,
    },
    {
        "category": "trust",
        "models": ["trust.Strike", "trust.Report", "trust.DeviceSighting"],
        "purpose": "Safety and fraud prevention",
        "legal_basis": "LEGITIMATE_USE",
        "retention": "device_sightings",
        "export": trust,
    },
    {
        "category": "notifications",
        "models": ["notifications.Notification"],
        "purpose": "Service messages",
        "legal_basis": "CONSENT",
        "retention": "notifications",
        "export": notifications,
    },
    {
        "category": "privacy",
        "models": ["privacy.ConsentRecord", "privacy.DataRequest", "privacy.Nominee"],
        "purpose": "Proof of consent and rights requests",
        "legal_basis": "LEGAL_OBLIGATION",
        "retention": "case_files",
        "export": privacy,
    },
    {
        "category": "cases",
        "models": ["cases.Case", "cases.CaseStatement"],
        "purpose": "Disputes, scams and claims",
        "legal_basis": "LEGITIMATE_USE",
        "retention": "case_files",
        "export": cases,
    },
]
