import django_filters
from django import forms
from django.db.models import Q

from apps.core.geo import bounding_box
from apps.market.models import Project

ALLOWED_ORDERING = {"created_at", "-created_at", "payment_amount", "-payment_amount"}
DEFAULT_RADIUS_KM = 10.0
MAX_SKILL_FILTERS = 20


def parse_near(value: str):
    try:
        lat_text, lng_text = value.split(",")
        lat, lng = float(lat_text), float(lng_text)
    except ValueError as error:
        raise forms.ValidationError("Use near=latitude,longitude.") from error
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise forms.ValidationError("Coordinates are out of range.")
    return lat, lng


def parse_skill_ids(value: str):
    try:
        ids = [int(part) for part in value.split(",") if part.strip()]
    except ValueError as error:
        raise forms.ValidationError("Use comma-separated skill ids.") from error
    return ids[:MAX_SKILL_FILTERS]


class NearField(forms.CharField):
    def clean(self, value):
        value = super().clean(value)
        return parse_near(value) if value else None


class SkillIdsField(forms.CharField):
    def clean(self, value):
        value = super().clean(value)
        return parse_skill_ids(value) if value else None


class NearFilter(django_filters.CharFilter):
    field_class = NearField


class SkillIdsFilter(django_filters.CharFilter):
    field_class = SkillIdsField


class ProjectFilter(django_filters.FilterSet):
    type = django_filters.NumberFilter(field_name="project_type_id")
    industry = django_filters.NumberFilter(field_name="industry_id")
    skills = SkillIdsFilter(method="filter_skills", max_length=200)
    work_mode = django_filters.ChoiceFilter(choices=Project.WorkMode.choices)
    min_payment = django_filters.NumberFilter(field_name="payment_amount", lookup_expr="gte", min_value=0)
    max_payment = django_filters.NumberFilter(field_name="payment_amount", lookup_expr="lte", min_value=0)
    search = django_filters.CharFilter(method="filter_search", max_length=100)
    ordering = django_filters.CharFilter(method="filter_ordering", max_length=30)
    near = NearFilter(method="filter_near", max_length=60)
    radius_km = django_filters.NumberFilter(method="ignore", min_value=0.5, max_value=100)
    recommended = django_filters.BooleanFilter(method="ignore")

    class Meta:
        model = Project
        fields = []

    def ignore(self, queryset, name, value):
        return queryset

    def filter_skills(self, queryset, name, value):
        return queryset.filter(requirements__skill_id__in=value).distinct()

    def filter_search(self, queryset, name, value):
        return queryset.filter(Q(title__icontains=value) | Q(description__icontains=value))

    def filter_ordering(self, queryset, name, value):
        if value in ALLOWED_ORDERING:
            return queryset.order_by(value, "-id")
        return queryset

    def filter_near(self, queryset, name, value):
        min_lat, max_lat, min_lng, max_lng = bounding_box(value[0], value[1], self.radius())
        return queryset.filter(
            latitude__gte=min_lat, latitude__lte=max_lat, longitude__gte=min_lng, longitude__lte=max_lng
        )

    def radius(self) -> float:
        radius = self.form.cleaned_data.get("radius_km")
        return float(radius) if radius else DEFAULT_RADIUS_KM

    def near_point(self):
        return self.form.cleaned_data.get("near")


FILTER_KEYS = set(ProjectFilter.base_filters)
