import html
import re
import unicodedata

import nh3

CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
MAX_CLEAN_PASSES = 3


def has_control_characters(value: str) -> bool:
    return bool(CONTROL_CHARACTERS.search(value))


def remove_html(value: str) -> str:
    for _ in range(MAX_CLEAN_PASSES):
        cleaned = html.unescape(nh3.clean(value, tags=set()))
        if cleaned == value:
            return cleaned
        value = cleaned
    return nh3.clean(value, tags=set())


def normalize_text(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip()


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if not domain:
        return "***"
    return f"{local[:1]}***@{domain}"
