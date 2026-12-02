from django.db import models
from rest_framework import serializers

from apps.core.fields import CleanCharField, SafeURLField

LONG_TEXT_LENGTH = 5000


def clean_plain_char_fields(fields):
    for name, field in fields.items():
        if type(field) is serializers.CharField and not field.read_only:
            fields[name] = CleanCharField(**field._kwargs)
    return fields


class CleanSerializer(serializers.Serializer):
    def get_fields(self):
        return clean_plain_char_fields(super().get_fields())


class CleanModelSerializer(serializers.ModelSerializer):
    serializer_field_mapping = {
        **serializers.ModelSerializer.serializer_field_mapping,
        models.CharField: CleanCharField,
        models.TextField: CleanCharField,
        models.URLField: SafeURLField,
    }

    def build_standard_field(self, field_name, model_field):
        field_class, field_kwargs = super().build_standard_field(field_name, model_field)
        if field_class is CleanCharField and not field_kwargs.get("max_length"):
            field_kwargs["max_length"] = LONG_TEXT_LENGTH
        return field_class, field_kwargs

    def get_fields(self):
        return clean_plain_char_fields(super().get_fields())
