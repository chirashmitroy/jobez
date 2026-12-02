import pytest
from rest_framework import serializers

from apps.core.fields import CleanCharField, SafeURLField
from apps.core.serializers import CleanSerializer


class NoteSerializer(CleanSerializer):
    title = serializers.CharField(max_length=20)
    body = CleanCharField(max_length=200, allow_blank=True)
    link = SafeURLField(required=False)


def validate(data):
    serializer = NoteSerializer(data=data)
    return serializer.is_valid(), serializer


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Hello  ", "Hello"),
        ("<b>Bold</b> move", "Bold move"),
        ("Tom & Jerry", "Tom & Jerry"),
        ("5 < 6", "5 < 6"),
        ("<script>alert(1)</script>Hi", "Hi"),
        ("&lt;script&gt;alert(1)&lt;/script&gt;Hi", "Hi"),
        ("Ｈｉ", "Hi"),
    ],
)
def test_clean_char_field_sanitises(raw, expected):
    ok, serializer = validate({"title": "t", "body": raw})

    assert ok, serializer.errors
    assert serializer.validated_data["body"] == expected


def test_plain_char_fields_are_upgraded_to_clean_fields():
    ok, serializer = validate({"title": "<i>Hi</i>", "body": ""})

    assert ok
    assert serializer.validated_data["title"] == "Hi"


@pytest.mark.parametrize("raw", ["bad\x00value", "bell\x07", "esc\x1b[0m"])
def test_control_characters_are_rejected(raw):
    ok, serializer = validate({"title": "t", "body": raw})

    assert not ok
    assert "body" in serializer.errors


def test_newlines_and_tabs_are_kept():
    ok, serializer = validate({"title": "t", "body": "line one\n\tline two"})

    assert ok
    assert serializer.validated_data["body"] == "line one\n\tline two"


def test_max_length_is_enforced():
    ok, serializer = validate({"title": "x" * 21, "body": ""})

    assert not ok
    assert "title" in serializer.errors


def test_clean_char_field_has_a_default_max_length():
    assert CleanCharField().max_length == 500


@pytest.mark.parametrize(
    "url",
    [
        "ftp://example.com/file",
        "https://user:pass@example.com/",
        "http://127.0.0.1/admin",
        "http://[::1]/",
        "https://example.com/" + "a" * 500,
        "javascript:alert(1)",
    ],
)
def test_safe_url_field_rejects_unsafe_links(url):
    ok, serializer = validate({"title": "t", "body": "", "link": url})

    assert not ok
    assert "link" in serializer.errors


def test_safe_url_field_accepts_normal_links():
    ok, serializer = validate({"title": "t", "body": "", "link": "https://github.com/asha/portfolio"})

    assert ok
