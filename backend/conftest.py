from datetime import timedelta

import pytest
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.billing.tests.factories import give_active_plan, give_billing_profile
from apps.notifications.defaults import ensure_default_templates
from apps.notifications.models import NotificationTemplate
from apps.privacy.defaults import ensure_privacy_defaults
from apps.privacy.models import (
    MANDATORY_PURPOSES,
    AgeDeclaration,
    ConsentRecord,
    PrivacyNotice,
    RetentionRule,
)
from apps.privacy.services.consent import consent_complete
from apps.trust.defaults import ensure_default_rules
from apps.trust.models import RiskRule
from apps.users.services.tokens import issue_tokens
from apps.users.tests.factories import make_profile


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


def database_fixture_for(request):
    marker = request.node.get_closest_marker("django_db")
    names = set(request.fixturenames)
    if marker is None and not names & {"db", "transactional_db"}:
        return None
    if (marker and marker.kwargs.get("transaction")) or "transactional_db" in names:
        return "transactional_db"
    return "db"


@pytest.fixture(autouse=True)
def default_risk_rules(request):
    fixture_name = database_fixture_for(request)
    if fixture_name is None:
        return
    request.getfixturevalue(fixture_name)
    ensure_default_rules(RiskRule)
    ensure_default_templates(NotificationTemplate)
    ensure_privacy_defaults(PrivacyNotice, RetentionRule, settings.PRIVACY_NOTICE_URL)


def give_consent(profile):
    notice = PrivacyNotice.objects.get(is_current=True)
    AgeDeclaration.objects.get_or_create(profile=profile, defaults={"is_adult": True})
    ConsentRecord.objects.bulk_create(
        ConsentRecord(
            profile=profile, purpose=purpose, notice_version=notice.version, granted=True, source="SIGN_UP"
        )
        for purpose in MANDATORY_PURPOSES
    )
    cache.delete(f"privacy:consent-ok:{profile.pk}")


class SignedInClient(APIClient):
    def sign_in(self, profile, consent=True):
        if consent and not ConsentRecord.objects.filter(profile=profile).exists():
            give_consent(profile)
        consent_complete(profile)
        refresh = issue_tokens(profile.account)
        self.cookies["access"] = str(refresh.access_token)
        self.cookies["refresh"] = str(refresh)
        self.get("/api/auth/csrf/")
        self.defaults["HTTP_X_CSRFTOKEN"] = self.cookies["csrftoken"].value
        self.profile = profile
        return self


@pytest.fixture
def api_client():
    return SignedInClient(enforce_csrf_checks=True)


@pytest.fixture
def profile(db):
    return make_profile()


@pytest.fixture
def signed_in(db, profile):
    return SignedInClient(enforce_csrf_checks=True).sign_in(profile)


@pytest.fixture
def client_for(db):
    def build(profile):
        return SignedInClient(enforce_csrf_checks=True).sign_in(profile)

    return build


def make_member(**fields):
    profile = make_profile(**fields)
    profile.account.date_joined = timezone.now() - timedelta(days=60)
    profile.account.save(update_fields=["date_joined"])
    give_active_plan(profile)
    give_billing_profile(profile)
    return profile


@pytest.fixture
def member(db):
    return make_member()


@pytest.fixture
def member_client(db, member):
    return SignedInClient(enforce_csrf_checks=True).sign_in(member)
