import pytest

from apps.trust.scoring import Rule, Signals, decide, pattern_is_safe, score_text

RULES = [
    Rule("PAYMENT_REQUEST", "registration fee", False, 30),
    Rule("PAYMENT_REQUEST", "security deposit", False, 30),
    Rule("CONTACT", r"(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b", True, 25),
    Rule("CONTACT", "whatsapp", False, 25),
    Rule("SHORTENER", "bit.ly/", False, 25),
    Rule("BLOCKED_DOMAIN", "scam.example", False, 60),
    Rule("TOO_GOOD", "earn daily", False, 20),
]


def signals(**overrides):
    values = {
        "contact_points": 25,
        "link_points": 10,
        "author_is_new": False,
        "new_account": False,
        "new_account_multiplier": 1.2,
        "low_quote_points": 15,
        "duplicate_points": 30,
    }
    values.update(overrides)
    return Signals(**values)


@pytest.mark.parametrize(
    ("text", "overrides", "expected"),
    [
        ("I can start Monday with my team.", {}, 0),
        ("Pay the registration fee first", {}, 30),
        ("registration fee and security deposit", {}, 60),
        ("WhatsApp me on 98765 43210", {}, 25),
        ("WhatsApp me on 98765 43210", {"contact_points": 5}, 5),
        ("see https://bit.ly/abc", {}, 25),
        ("see https://bit.ly/abc", {"author_is_new": True}, 35),
        ("visit scam.example now", {}, 60),
        ("earn daily", {}, 20),
        ("fair quote", {"quote_ratio": 0.3}, 15),
        ("fair quote", {"quote_ratio": 0.6}, 0),
        ("same text", {"duplicate_count": 5}, 30),
        ("same text", {"duplicate_count": 4}, 0),
        ("registration fee, whatsapp 9876543210", {"new_account": True}, 66),
    ],
)
def test_score_table(text, overrides, expected):
    score, _ = score_text(RULES, text, signals(**overrides))

    assert score == expected


def test_reasons_are_short_and_unique():
    _, reasons = score_text(RULES, "registration fee, security deposit, whatsapp", signals())

    assert reasons == ["Asks for money up front", "Shares contact details"]


@pytest.mark.parametrize(
    ("content_type", "score", "expected"),
    [
        ("PROJECT", 29.9, "ALLOW"),
        ("PROJECT", 30, "HOLD"),
        ("APPLICATION", 59, "HOLD"),
        ("APPLICATION", 60, "BLOCK"),
        ("MESSAGE", 10, "ALLOW"),
        ("MESSAGE", 45, "WARN"),
        ("MESSAGE", 75, "BLOCK"),
    ],
)
def test_decisions(content_type, score, expected):
    assert decide(content_type, score) == expected


@pytest.mark.parametrize(("pattern", "safe"), [(r"\bt\.me/", True), (r"(a+)+$", False), ("[", False)])
def test_pattern_safety(pattern, safe):
    assert pattern_is_safe(pattern) is safe
