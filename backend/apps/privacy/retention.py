import time
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from apps.billing.models import BillingProfile, Invoice, Subscription
from apps.cases.models import Case, CaseSnapshot
from apps.cases.services.snapshot import replace_snapshot
from apps.chat.models import Conversation, Message
from apps.core.audit import append_audit
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.privacy.models import RetentionRule, RetentionRun
from apps.privacy.services.erasure import DELETED_NAME, anonymise_profile, deactivate, redacted_data
from apps.privacy.services.holds import held_profile_ids
from apps.privacy.services.requests import purge_export_files
from apps.ranking.models import RankingEvent
from apps.trust.models import Decision, DeviceSighting, RiskAssessment
from apps.users.models import Profile

HELD_DECISION_KEEP_DAYS = 730
INACTIVE_WARNING_DAYS = 30
CHUNK = 1000


def remove(queryset, dry_run: bool) -> int:
    count = queryset.count()
    if not dry_run:
        while ids := list(queryset.values_list("pk", flat=True)[:CHUNK]):
            queryset.model.objects.filter(pk__in=ids).delete()
    return count


def notifications(cutoff, held, dry_run):
    return remove(Notification.objects.filter(created_at__lt=cutoff).exclude(recipient_id__in=held), dry_run)


def chat_messages(cutoff, held, dry_run):
    stale = Conversation.objects.filter(
        Q(last_message_at__lt=cutoff) | Q(last_message_at__isnull=True, created_at__lt=cutoff)
    )
    stale = stale.exclude(members__profile_id__in=held)
    return remove(Message.objects.filter(conversation__in=stale), dry_run)


def risk_assessments(cutoff, held, dry_run):
    held_cutoff = timezone.now() - timedelta(days=HELD_DECISION_KEEP_DAYS)
    expired = Q(decision=Decision.ALLOW, created_at__lt=cutoff) | Q(created_at__lt=held_cutoff)
    return remove(RiskAssessment.objects.filter(expired).exclude(author_id__in=held), dry_run)


def device_sightings(cutoff, held, dry_run):
    return remove(DeviceSighting.objects.filter(last_seen__lt=cutoff).exclude(profile_id__in=held), dry_run)


def ranking_events(cutoff, held, dry_run):
    return remove(RankingEvent.objects.filter(created_at__lt=cutoff), dry_run)


def data_export_files(cutoff, held, dry_run):
    return 0 if dry_run else purge_export_files()


def security_logs(cutoff, held, dry_run):
    return 0


def inactive_profiles(cutoff):
    paying = Subscription.objects.filter(ends_at__gt=timezone.now()).values("profile_id")
    quiet = Q(account__last_login__lt=cutoff) | Q(
        account__last_login__isnull=True, account__date_joined__lt=cutoff
    )
    return (
        Profile.objects.filter(quiet, account__is_staff=False)
        .exclude(pk__in=paying)
        .exclude(first_name=DELETED_NAME)
    )


def inactive_account(cutoff, held, dry_run):
    warn_cutoff = cutoff + timedelta(days=INACTIVE_WARNING_DAYS)
    if not dry_run:
        for profile in (
            inactive_profiles(warn_cutoff)
            .exclude(pk__in=held)
            .exclude(account__last_login__lt=cutoff)[:CHUNK]
        ):
            notify(
                profile,
                "privacy.inactive_warning",
                {"days": INACTIVE_WARNING_DAYS},
                {},
                f"inactive:{cutoff:%Y%m}",
            )
    due = inactive_profiles(cutoff).exclude(pk__in=held).select_related("account")
    count = due.count()
    if not dry_run:
        for profile in due[:CHUNK]:
            deactivate(profile.account)
            anonymise_profile(profile)
    return count


def financial(cutoff, held, dry_run):
    old = Invoice.objects.filter(issued_at__lt=cutoff, profile__first_name=DELETED_NAME).exclude(
        profile_id__in=held
    )
    old = old.exclude(buyer_legal_name=DELETED_NAME)
    count = old.count()
    if not dry_run:
        BillingProfile.objects.filter(profile__invoices__in=old).delete()
        old.update(buyer_legal_name=DELETED_NAME, buyer_address="", buyer_gstin="")
    return count


def case_files(cutoff, held, dry_run):
    closed = Case.objects.filter(status=Case.Status.CLOSED, updated_at__lt=cutoff, legal_hold=False)
    closed = closed.exclude(complainant_id__in=held).exclude(respondent_id__in=held)
    snapshots = CaseSnapshot.objects.filter(case__in=closed, purged=False).select_related("case")
    count = snapshots.count()
    if not dry_run:
        for snapshot in snapshots[:CHUNK]:
            data = snapshot.data
            for profile_id in (snapshot.case.complainant_id, snapshot.case.respondent_id):
                data = redacted_data(data, profile_id)
            replace_snapshot(snapshot, data, None, "retention")
    return count


RULE_FUNCTIONS = {
    "inactive_account": inactive_account,
    "chat_messages": chat_messages,
    "notifications": notifications,
    "risk_assessments": risk_assessments,
    "device_sightings": device_sightings,
    "security_logs": security_logs,
    "ranking_events": ranking_events,
    "financial": financial,
    "case_files": case_files,
    "data_export_files": data_export_files,
}


def apply_rule(rule: RetentionRule, held: set, dry_run: bool) -> RetentionRun:
    started = time.monotonic()
    cutoff = timezone.now() - timedelta(days=rule.keep_days)
    affected = RULE_FUNCTIONS[rule.key](cutoff, held, dry_run)
    run = RetentionRun.objects.create(
        rule=rule,
        affected=affected,
        skipped_held=len(held),
        dry_run=dry_run,
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    append_audit("privacy", None, "retention.run", rule, {"affected": affected, "dry_run": dry_run})
    return run


def apply_retention(dry_run: bool = False) -> list:
    held = held_profile_ids()
    rules = RetentionRule.objects.filter(is_active=True, key__in=RULE_FUNCTIONS).order_by("key")
    return [apply_rule(rule, held, dry_run) for rule in rules]
