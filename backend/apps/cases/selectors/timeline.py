from dataclasses import dataclass
from datetime import datetime

from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.billing.models import Payment, Refund, Subscription
from apps.cases.models import Case, CaseEvent
from apps.interactions.models import Application, Review
from apps.market.models import Project
from apps.notifications.models import Notification
from apps.trust.models import Flag, Report, RiskAssessment, Strike
from apps.users.models import Profile
from apps.verification.models import Credential

MONEY_SOURCES = {"billing"}
COMMUNICATION_SOURCES = {"chat", "notifications"}


@dataclass
class TimelineItem:
    at: datetime
    actor: str
    source: str
    description: str
    link: str
    after_snapshot: bool = False

    @property
    def local_time(self) -> str:
        return f"{timezone.localtime(self.at):%d %b %Y %H:%M} IST"


def as_datetime(value):
    return parse_datetime(value) if isinstance(value, str) else value


def account_items(profile: Profile) -> list:
    items = [
        TimelineItem(
            profile.account.date_joined, profile.full_name, "accounts", "Signed up", f"profile:{profile.pk}"
        )
    ]
    if profile.phone_verified_at:
        items.append(
            TimelineItem(profile.phone_verified_at, profile.full_name, "accounts", "Phone verified", "")
        )
    if profile.kyc_verified_at:
        items.append(
            TimelineItem(
                profile.kyc_verified_at, profile.full_name, "accounts", f"KYC {profile.kyc_status}", ""
            )
        )
    return items


def billing_items(profile: Profile) -> list:
    items = [
        TimelineItem(
            item.created_at,
            profile.full_name,
            "billing",
            f"Subscription {item.plan.display_name} {item.status}",
            f"subscription:{item.pk}",
        )
        for item in Subscription.objects.filter(profile=profile).select_related("plan")
    ]
    items += [
        TimelineItem(
            item.created_at,
            profile.full_name,
            "billing",
            f"Payment ₹{item.amount} {item.status}",
            f"payment:{item.pk}",
        )
        for item in Payment.objects.filter(profile=profile)
    ]
    items += [
        TimelineItem(
            item.created_at,
            profile.full_name,
            "billing",
            f"Refund ₹{item.amount} {item.status}",
            f"refund:{item.pk}",
        )
        for item in Refund.objects.filter(payment__profile=profile)
    ]
    return items


def market_items(profile: Profile) -> list:
    items = [
        TimelineItem(
            item.created_at,
            profile.full_name,
            "market",
            f"Posted project “{item.title}”",
            f"project:{item.pk}",
        )
        for item in Project.objects.filter(owner=profile)
    ]
    items += [
        TimelineItem(
            item.created_at,
            profile.full_name,
            "interactions",
            f"Applied to project {item.project_id} ({item.status})",
            f"application:{item.pk}",
        )
        for item in Application.objects.filter(applicant=profile)
    ]
    items += [
        TimelineItem(
            item.created_at,
            profile.full_name,
            "interactions",
            f"Reviewed profile {item.reviewee_id}: {item.rating}★",
            f"review:{item.pk}",
        )
        for item in Review.objects.filter(reviewer=profile)
    ]
    return items


def trust_items(profile: Profile) -> list:
    items = [
        TimelineItem(
            item.created_at,
            profile.full_name,
            "trust",
            f"Risk check {item.content_type} {item.decision} ({item.score})",
            f"risk:{item.pk}",
        )
        for item in RiskAssessment.objects.filter(author=profile)
    ]
    items += [
        TimelineItem(item.created_at, "", "trust", f"Reported for {item.reason}", f"report:{item.pk}")
        for item in Report.objects.filter(target_profile=profile)
    ]
    items += [
        TimelineItem(item.created_at, "staff", "trust", f"Strike {item.level}", f"strike:{item.pk}")
        for item in Strike.objects.filter(profile=profile)
    ]
    items += [
        TimelineItem(item.created_at, "system", "trust", f"Flag {item.kind} {item.status}", f"flag:{item.pk}")
        for item in Flag.objects.filter(profile=profile)
    ]
    return items


def other_items(profile: Profile) -> list:
    items = [
        TimelineItem(
            item.created_at,
            profile.full_name,
            "verification",
            f"Credential “{item.title}” {item.level}",
            f"credential:{item.pk}",
        )
        for item in Credential.objects.filter(profile=profile)
    ]
    items += [
        TimelineItem(
            item.created_at, "platform", "notifications", f"Told: {item.title}", f"notification:{item.pk}"
        )
        for item in Notification.objects.filter(recipient=profile).exclude(template_key="security.otp")[:300]
    ]
    return items


def chat_items(snapshot) -> list:
    if snapshot is None:
        return []
    return [
        TimelineItem(
            as_datetime(message["at"]),
            f"profile {message['sender_id']}",
            "chat",
            f"{message['body'][:140]} [{message['risk_decision']}{', hidden' if message['hidden'] else ''}]",
            f"message:{message['id']}",
        )
        for message in snapshot.data.get("chat", [])
    ]


def case_items(case: Case) -> list:
    return [
        TimelineItem(
            event.created_at,
            f"account {event.actor_id}" if event.actor_id else "system",
            "case",
            event.kind,
            f"event:{event.pk}",
        )
        for event in CaseEvent.objects.filter(case=case)
    ]


def first_interaction(case: Case):
    if case.application_id:
        return case.application.created_at
    return case.created_at


def build_timeline(case: Case, filters: dict | None = None) -> list:
    filters = filters or {}
    profiles = [profile for profile in (case.complainant, case.respondent) if profile]
    profiles += list(case.linked_profiles.all())
    if filters.get("party"):
        profiles = [profile for profile in profiles if profile.pk == int(filters["party"])]
    snapshot = case.snapshots.filter(purged=False).order_by("-taken_at").first()
    items = chat_items(snapshot) + case_items(case)
    for profile in profiles:
        items += (
            account_items(profile) + billing_items(profile) + market_items(profile) + trust_items(profile)
        )
        items += other_items(profile)
    return filter_items(items, case, snapshot, filters)


def filter_items(items: list, case: Case, snapshot, filters: dict) -> list:
    start = filters.get("since") or (None if filters.get("from_creation") else first_interaction(case))
    end = filters.get("until")
    if start:
        items = [item for item in items if item.at >= start]
    if end:
        items = [item for item in items if item.at <= end]
    if filters.get("money_only"):
        items = [item for item in items if item.source in MONEY_SOURCES]
    if filters.get("communication_only"):
        items = [item for item in items if item.source in COMMUNICATION_SOURCES]
    if filters.get("source"):
        items = [item for item in items if item.source == filters["source"]]
    for item in items:
        item.after_snapshot = snapshot is not None and item.source != "chat" and item.at > snapshot.taken_at
    return sorted(items, key=lambda item: item.at)
