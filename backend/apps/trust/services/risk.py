import hashlib
import re
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from apps.trust.models import RiskAssessment
from apps.trust.scoring import Signals, decide, score_text
from apps.trust.selectors import account_is_new, active_rules, trust_tier
from apps.users.models import Profile

DAY_SECONDS = 86400
HOLD_SECONDS = 3600


@dataclass
class RiskResult:
    score: float
    decision: str
    reasons: list
    assessment: RiskAssessment


def normalised_hash(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", text.lower()).strip()
    return hashlib.sha256(collapsed.encode()).hexdigest()


def count_duplicate(author: Profile, text: str) -> int:
    key = f"dup:{author.pk}:{normalised_hash(text)}"
    cache.add(key, 0, DAY_SECONDS)
    return cache.incr(key)


def hold_key(profile_id: int) -> str:
    return f"content_hold:{profile_id}"


def hold_new_content(profile_id: int, seconds: int = HOLD_SECONDS) -> bool:
    return cache.add(hold_key(profile_id), 1, seconds)


def content_is_held(profile_id: int) -> bool:
    return cache.get(hold_key(profile_id)) is not None


def build_signals(author: Profile, text: str, extra: dict) -> Signals:
    points = settings.TRUST_RISK_POINTS
    accepted = extra.get("accepted", False)
    return Signals(
        contact_points=points["contact_after_acceptance"] if accepted else points["contact"],
        link_points=points["link_from_new"],
        author_is_new=trust_tier(author) == "NEW",
        new_account=account_is_new(author),
        new_account_multiplier=points["new_account_multiplier"],
        quote_ratio=extra.get("quote_ratio"),
        low_quote_points=points["low_quote"],
        duplicate_count=count_duplicate(author, text),
        duplicate_points=points["duplicate"],
    )


def held_decision(content_type: str, decision: str) -> str:
    if decision != "ALLOW":
        return decision
    return "WARN" if content_type == "MESSAGE" else "HOLD"


def assess_content(
    author: Profile, content_type: str, object_id, text: str, extra: dict | None = None
) -> RiskResult:
    score, reasons = score_text(active_rules(), text or "", build_signals(author, text or "", extra or {}))
    decision = decide(content_type, score)
    if content_is_held(author.pk):
        decision = held_decision(content_type, decision)
        reasons.append("Account activity is under review")
    assessment = RiskAssessment.objects.create(
        content_type=content_type,
        object_id=object_id,
        author=author,
        score=score,
        decision=decision,
        reasons=reasons,
    )
    return RiskResult(score, decision, reasons, assessment)


def attach_object(assessment: RiskAssessment, object_id: int) -> None:
    assessment.object_id = object_id
    assessment.save(update_fields=["object_id", "updated_at"])
