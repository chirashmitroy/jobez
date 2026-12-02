import re
from dataclasses import dataclass

PER_MATCH_KINDS = ("PAYMENT_REQUEST", "TOO_GOOD", "CUSTOM")
ONCE_PER_KIND = ("CONTACT", "SHORTENER", "BLOCKED_DOMAIN")
LINK_PATTERN = re.compile(r"https?://|www\.")
MAX_TEXT_LENGTH = 5000
NESTED_QUANTIFIER = re.compile(r"\([^)]*[+*][^)]*\)\s*[+*{]")
KIND_LABELS = {
    "PAYMENT_REQUEST": "Asks for money up front",
    "CONTACT": "Shares contact details",
    "SHORTENER": "Uses a link shortener",
    "BLOCKED_DOMAIN": "Links to a blocked site",
    "TOO_GOOD": "Too-good-to-be-true wording",
    "CUSTOM": "Matches a moderation rule",
}

compiled_patterns = {}


@dataclass
class Rule:
    kind: str
    pattern: str
    is_regex: bool
    points: int


@dataclass
class Signals:
    contact_points: int
    link_points: int
    author_is_new: bool
    new_account: bool
    new_account_multiplier: float
    quote_ratio: float | None = None
    low_quote_points: int = 0
    duplicate_count: int = 0
    duplicate_points: int = 0
    duplicate_threshold: int = 5


def pattern_is_safe(pattern: str) -> bool:
    if len(pattern) > 200 or NESTED_QUANTIFIER.search(pattern):
        return False
    try:
        re.compile(pattern)
    except re.error:
        return False
    return True


def rule_matches(rule: Rule, text: str) -> bool:
    if not rule.is_regex:
        return rule.pattern in text
    compiled = compiled_patterns.get(rule.pattern)
    if compiled is None:
        compiled = re.compile(rule.pattern)
        compiled_patterns[rule.pattern] = compiled
    return compiled.search(text) is not None


def rule_points(rules, text, signals):
    score = 0.0
    reasons = []
    best_once = {}
    for rule in rules:
        if not rule_matches(rule, text):
            continue
        if rule.kind in PER_MATCH_KINDS:
            score += rule.points
            reasons.append(KIND_LABELS[rule.kind])
        else:
            points = signals.contact_points if rule.kind == "CONTACT" else rule.points
            best_once[rule.kind] = max(best_once.get(rule.kind, 0), points)
    for kind, points in best_once.items():
        score += points
        reasons.append(KIND_LABELS[kind])
    return score, reasons


def score_text(rules, text: str, signals: Signals):
    text = text.lower()[:MAX_TEXT_LENGTH]
    score, reasons = rule_points(rules, text, signals)
    if signals.author_is_new and LINK_PATTERN.search(text):
        score += signals.link_points
        reasons.append("Link from a new account")
    if signals.quote_ratio is not None and signals.quote_ratio < 0.5:
        score += signals.low_quote_points
        reasons.append("Quote far below budget")
    if signals.duplicate_count >= signals.duplicate_threshold:
        score += signals.duplicate_points
        reasons.append("Same text sent many times")
    if signals.new_account:
        score *= signals.new_account_multiplier
    return round(score, 1), list(dict.fromkeys(reasons))


def decide(content_type: str, score: float) -> str:
    if score >= 60:
        return "BLOCK"
    if score >= 30:
        return "WARN" if content_type == "MESSAGE" else "HOLD"
    return "ALLOW"
