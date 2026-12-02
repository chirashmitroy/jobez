GENERIC_QUESTIONS = [
    (
        "Which practice best reduces rework on a client project?",
        ["Skip reviews", "Agree specs in writing", "Start early", "Use cheaper parts"],
        1,
    ),
    (
        "What should you do before quoting a price?",
        ["Guess", "Copy a rival", "Understand the scope", "Quote the maximum"],
        2,
    ),
    (
        "Which document records what was agreed?",
        ["A chat emoji", "A signed agreement", "A phone call", "A rumour"],
        1,
    ),
    (
        "When a deadline will slip you should",
        ["Hide it", "Tell the client early", "Stop replying", "Charge more"],
        1,
    ),
    (
        "Safe handling of client data means",
        ["Sharing freely", "Need-to-know access", "Posting online", "Keeping copies forever"],
        1,
    ),
    ("A good acceptance test is", ["Vague", "Measurable", "Optional", "Secret"], 1),
    (
        "Which is a sign of a scam?",
        ["Clear milestones", "Upfront registration fee", "Written scope", "Fair quote"],
        1,
    ),
    ("Version control helps you", ["Lose work", "Track changes", "Avoid backups", "Hide history"], 1),
    (
        "Before handover you should",
        ["Skip testing", "Test against the scope", "Delete files", "Change the price"],
        1,
    ),
    ("An invoice should include", ["Only a total", "Line items and tax", "Your password", "Nothing"], 1),
]
SKILL_QUESTIONS = {
    "python": [("Which keyword defines a function in Python?", ["func", "def", "lambda", "fn"], 1)],
    "django": [
        ("Which Django layer maps URLs to views?", ["models.py", "urls.py", "admin.py", "apps.py"], 1)
    ],
    "autocad": [("Which AutoCAD command draws a straight line?", ["CIRCLE", "LINE", "TRIM", "HATCH"], 1)],
    "carpentry": [
        ("Which joint is strongest for drawer corners?", ["Butt joint", "Dovetail", "Glue only", "Nail"], 1)
    ],
}
PASS_MARK = 60
MAX_VIOLATIONS = 3


def questions_for(skill_slug: str) -> list:
    specific = SKILL_QUESTIONS.get(skill_slug, [])
    return (specific + GENERIC_QUESTIONS)[:10]


def grade(skill_slug: str, answers: dict) -> float:
    questions = questions_for(skill_slug)
    correct = sum(1 for index, (_, _, right) in enumerate(questions) if answers.get(str(index)) == str(right))
    return round(100 * correct / len(questions), 1)
