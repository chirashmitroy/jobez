import hashlib
import json

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.billing.models import Payment, Subscription
from apps.cases.models import Case, CaseSnapshot
from apps.cases.services.events import record_event
from apps.cases.services.linked import linked_accounts
from apps.chat.models import Message
from apps.core.models import AuditEntry
from apps.notifications.models import Notification
from apps.trust.models import DeviceSighting, Report, RiskAssessment, Strike
from apps.users.models import Profile


def canonical(data: dict) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)


def profile_data(profile: Profile) -> dict:
    subscriptions = Subscription.objects.filter(profile=profile).select_related("plan").order_by("created_at")
    return {
        "id": profile.pk,
        "name": profile.full_name,
        "email": profile.account.email,
        "phone": profile.phone,
        "standing": profile.standing,
        "kyc_status": profile.kyc_status,
        "kyc_verified_name": profile.kyc_verified_name,
        "gstin": profile.gstin,
        "joined": profile.account.date_joined,
        "plans": [
            {
                "tier": item.plan.tier,
                "status": item.status,
                "starts_at": item.starts_at,
                "ends_at": item.ends_at,
            }
            for item in subscriptions
        ],
    }


def chat_between(party_ids: list) -> list:
    messages = (
        Message.objects.filter(conversation__members__profile_id=party_ids[0], sender_id__in=party_ids)
        .filter(conversation__members__profile_id=party_ids[-1])
        .order_by("created_at")
        .distinct()
    )
    return [
        {
            "id": item.pk,
            "sender_id": item.sender_id,
            "body": item.body,
            "attachment": item.attachment_name,
            "risk_decision": item.risk_decision,
            "hidden": item.is_hidden,
            "at": item.created_at,
        }
        for item in messages
    ]


def trust_data(party_ids: list) -> dict:
    return {
        "risk_assessments": list(
            RiskAssessment.objects.filter(author_id__in=party_ids).values(
                "id", "author_id", "content_type", "object_id", "score", "decision", "reasons", "created_at"
            )
        ),
        "reports": list(
            Report.objects.filter(Q(target_profile_id__in=party_ids) | Q(reporter_id__in=party_ids)).values(
                "id", "reporter_id", "target_profile_id", "reason", "status", "created_at"
            )
        ),
        "strikes": list(
            Strike.objects.filter(profile_id__in=party_ids).values("id", "profile_id", "level", "created_at")
        ),
        "devices": list(
            DeviceSighting.objects.filter(profile_id__in=party_ids).values(
                "profile_id", "device_hash", "ip_hash", "first_seen", "last_seen"
            )
        ),
    }


def engagement_data(case: Case) -> dict:
    project = case.project
    application = case.application
    return {
        "project": None
        if project is None
        else {
            "id": project.pk,
            "title": project.title,
            "payment_amount": project.payment_amount,
            "payment_terms": project.payment_terms,
            "terms_and_conditions": project.terms_and_conditions,
        },
        "application": None
        if application is None
        else {
            "id": application.pk,
            "status": application.status,
            "quoted_amount": application.quoted_amount,
            "timeline_days": application.timeline_days,
            "cover_note": application.cover_note,
            "payment_status_note": application.payment_status_note,
        },
        "audit": list(
            AuditEntry.objects.filter(stream=f"project:{project.pk}").values(
                "sequence", "action", "actor_id", "data", "hash", "created_at"
            )
        )
        if project
        else [],
    }


def build_snapshot_data(case: Case) -> dict:
    parties = [profile for profile in (case.complainant, case.respondent) if profile is not None]
    party_ids = [profile.pk for profile in parties] + list(case.linked_profiles.values_list("pk", flat=True))
    return {
        "case": {
            "number": case.number,
            "kind": case.kind,
            "category": case.category,
            "incident_date": case.incident_date,
        },
        "profiles": [profile_data(profile) for profile in parties],
        "engagement": engagement_data(case),
        "chat": chat_between(party_ids[:2]) if len(parties) == 2 else [],
        "trust": trust_data(party_ids),
        "linked_accounts": [link.as_dict() for link in linked_accounts(parties)],
        "payments": list(
            Payment.objects.filter(profile_id__in=party_ids).values(
                "id", "profile_id", "amount", "status", "gateway_payment_id", "captured_at"
            )
        ),
        "notifications": list(
            Notification.objects.filter(recipient_id__in=party_ids).values(
                "recipient_id", "template_key", "title", "created_at"
            )[:500]
        ),
    }


def take_snapshot(case_id: int, actor=None) -> CaseSnapshot:
    case = Case.objects.select_related(
        "complainant__account", "respondent__account", "project", "application"
    ).get(pk=case_id)
    data = json.loads(canonical(build_snapshot_data(case)))
    snapshot = CaseSnapshot.objects.create(
        case=case,
        taken_at=timezone.now(),
        data=data,
        sha256=hashlib.sha256(canonical(data).encode()).hexdigest(),
    )
    record_event(case, "SNAPSHOT_TAKEN", actor, {"snapshot_id": snapshot.pk, "sha256": snapshot.sha256})
    return snapshot


def replace_snapshot(snapshot: CaseSnapshot, data: dict, actor, reason: str) -> CaseSnapshot:
    with transaction.atomic():
        replacement = CaseSnapshot.objects.create(
            case=snapshot.case,
            taken_at=snapshot.taken_at,
            data=data,
            sha256=hashlib.sha256(canonical(data).encode()).hexdigest(),
        )
        CaseSnapshot.objects.filter(pk=snapshot.pk).update(purged=True, data={})
        record_event(
            snapshot.case,
            "SNAPSHOT_REDACTED",
            actor,
            {
                "purged_id": snapshot.pk,
                "purged_sha256": snapshot.sha256,
                "new_id": replacement.pk,
                "reason": reason,
            },
        )
    return replacement
