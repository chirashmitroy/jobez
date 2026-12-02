import ipaddress
from urllib.parse import urlsplit

from rest_framework import serializers

from apps.core.text import has_control_characters, normalize_text, remove_html

DEFAULT_TEXT_LENGTH = 500
MAX_URL_LENGTH = 500


class CleanCharField(serializers.CharField):
    def __init__(self, **kwargs):
        kwargs.setdefault("max_length", DEFAULT_TEXT_LENGTH)
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        value = normalize_text(value)
        if has_control_characters(value):
            raise serializers.ValidationError("Contains characters that are not allowed.")
        value = remove_html(value).strip()
        if not value and not self.allow_blank:
            raise serializers.ValidationError("This field may not be blank.")
        return value


def is_ip_literal(host):
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


class SafeURLField(serializers.URLField):
    def __init__(self, **kwargs):
        kwargs["max_length"] = min(kwargs.get("max_length") or MAX_URL_LENGTH, MAX_URL_LENGTH)
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https"):
            raise serializers.ValidationError("Only http and https links are allowed.")
        if parts.username or parts.password:
            raise serializers.ValidationError("Links must not contain a username or password.")
        if not parts.hostname or is_ip_literal(parts.hostname):
            raise serializers.ValidationError("Links must use a domain name.")
        return value


class SameOwnerPrimaryKeyField(serializers.PrimaryKeyRelatedField):
    def __init__(self, owner_field, **kwargs):
        self.owner_field = owner_field
        super().__init__(**kwargs)

    def get_queryset(self):
        owner = self.context["owner"]
        return super().get_queryset().filter(**{self.owner_field: owner})
