from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.billing.models import Purchase, WebhookEvent
from apps.billing.services.subscriptions import start_purchase
from apps.core.audit import append_audit
from apps.core.exceptions import RuleBroken
from apps.core.providers import get_provider
from apps.core.signals import skill_assessed
from apps.market.models import ProfileSkill, Skill
from apps.notifications.services import notify
from apps.users.models import Profile
from apps.verification.models import Funding, SkillAssessment
from apps.verification.services.funding import locked_plan_subscription, quota_left

RETRY_DAYS = 30
OPEN_STATUSES = (SkillAssessment.Status.AWAITING_PAYMENT, SkillAssessment.Status.INVITED)


def check_can_assess(profile: Profile, skill: Skill) -> None:
    if not skill.is_technical:
        raise RuleBroken("Only technical skills can be assessed.")
    if not ProfileSkill.objects.filter(profile=profile, skill=skill).exists():
        raise RuleBroken("Add this skill to your profile first.")
    attempts = SkillAssessment.objects.filter(profile=profile, skill=skill)
    now = timezone.now()
    if attempts.filter(status__in=OPEN_STATUSES).exists():
        raise RuleBroken("You already have an assessment in progress for this skill.")
    if attempts.filter(passed=True, valid_until__gt=now).exists():
        raise RuleBroken("You already passed this assessment.")
    if attempts.filter(passed=False, completed_at__gt=now - timedelta(days=RETRY_DAYS)).exists():
        raise RuleBroken("You can retake this assessment 30 days after your last attempt.")


def send_invite(assessment: SkillAssessment) -> SkillAssessment:
    assessment_provider = get_provider("ASSESSMENT_PROVIDER_CLASS")
    provider_ref, test_url = assessment_provider.invite(assessment.profile, assessment.skill)
    assessment.provider = assessment_provider.name
    assessment.provider_ref = provider_ref
    assessment.test_url = test_url
    assessment.status = SkillAssessment.Status.INVITED
    assessment.save(update_fields=["provider", "provider_ref", "test_url", "status", "updated_at"])
    return assessment


def request_assessment(profile: Profile, skill: Skill):
    check_can_assess(profile, skill)
    with transaction.atomic():
        subscription = locked_plan_subscription(profile)
        used = subscription.assessments.filter(funding=Funding.PLAN).count() if subscription else 0
        if quota_left(subscription, used, "assessment_quota"):
            assessment = SkillAssessment.objects.create(
                profile=profile,
                skill=skill,
                status=SkillAssessment.Status.AWAITING_PAYMENT,
                funding=Funding.PLAN,
                subscription=subscription,
            )
            return send_invite(assessment), None
        assessment = SkillAssessment.objects.create(
            profile=profile,
            skill=skill,
            status=SkillAssessment.Status.AWAITING_PAYMENT,
            funding=Funding.PURCHASE,
        )
        purchase, checkout = start_purchase(
            profile, Purchase.Kind.ASSESSMENT, settings.ASSESSMENT_PRICE, assessment.pk
        )
        assessment.purchase = purchase
        assessment.save(update_fields=["purchase", "updated_at"])
    return assessment, checkout


def invite_paid_assessment(purchase: Purchase) -> None:
    with transaction.atomic():
        assessment = (
            SkillAssessment.objects.select_for_update()
            .select_related("profile", "skill")
            .filter(pk=purchase.target_id, purchase=purchase, status=SkillAssessment.Status.AWAITING_PAYMENT)
            .first()
        )
        if assessment is not None:
            send_invite(assessment)


def record_result_event(provider_name: str, provider_ref: str) -> bool:
    try:
        with transaction.atomic():
            WebhookEvent.objects.create(
                provider=provider_name, event_id=f"result:{provider_ref}", payload_hash=""
            )
    except IntegrityError:
        return False
    return True


def apply_pass(assessment: SkillAssessment) -> None:
    assessment.valid_until = assessment.completed_at + timedelta(days=settings.ASSESSMENT_VALID_DAYS)
    ProfileSkill.objects.filter(profile=assessment.profile, skill=assessment.skill).update(
        assessed_until=assessment.valid_until
    )
    profile = assessment.profile
    transaction.on_commit(lambda: skill_assessed.send(sender=SkillAssessment, profile=profile))


def handle_assessment_webhook(request) -> None:
    assessment_provider = get_provider("ASSESSMENT_PROVIDER_CLASS")
    result = assessment_provider.parse_result(request)
    with transaction.atomic():
        assessment = (
            SkillAssessment.objects.select_for_update()
            .select_related("profile", "skill")
            .filter(provider_ref=result.provider_ref, status=SkillAssessment.Status.INVITED)
            .first()
        )
        if assessment is None or not record_result_event(assessment_provider.name, result.provider_ref):
            return
        assessment.status = SkillAssessment.Status.COMPLETED
        assessment.score = result.score
        assessment.passed = result.passed
        assessment.completed_at = timezone.now()
        if result.passed:
            apply_pass(assessment)
        assessment.save()
        append_audit("verification", None, "assessment.completed", assessment, {"passed": result.passed})
        notify(assessment.profile, "verification.assessment_result", {"skill": assessment.skill.name})
