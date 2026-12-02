DEFAULT_RULES = [
    ("PAYMENT_REQUEST", "registration fee", False, 30),
    ("PAYMENT_REQUEST", "security deposit", False, 30),
    ("PAYMENT_REQUEST", "pay first", False, 30),
    ("PAYMENT_REQUEST", "advance payment", False, 30),
    ("PAYMENT_REQUEST", "processing fee", False, 30),
    ("PAYMENT_REQUEST", "refundable deposit", False, 30),
    ("CONTACT", r"(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b", True, 25),
    ("CONTACT", r"[a-z0-9._%+-]+@[a-z0-9-]+\.[a-z.]{2,}", True, 25),
    ("CONTACT", "whatsapp", False, 25),
    ("CONTACT", "telegram", False, 25),
    ("CONTACT", r"\bwa\.me/", True, 25),
    ("CONTACT", r"\bt\.me/", True, 25),
    ("SHORTENER", "bit.ly/", False, 25),
    ("SHORTENER", "tinyurl.com", False, 25),
    ("SHORTENER", "goo.gl/", False, 25),
    ("SHORTENER", "cutt.ly/", False, 25),
    ("SHORTENER", "rb.gy/", False, 25),
    ("SHORTENER", "is.gd/", False, 25),
    ("TOO_GOOD", "guaranteed income", False, 20),
    ("TOO_GOOD", "earn daily", False, 20),
    ("TOO_GOOD", "no experience needed", False, 20),
    ("TOO_GOOD", "work from home and earn", False, 20),
]


def ensure_default_rules(risk_rule_model):
    for kind, pattern, is_regex, points in DEFAULT_RULES:
        risk_rule_model.objects.get_or_create(
            kind=kind, pattern=pattern, defaults={"is_regex": is_regex, "points": points}
        )
