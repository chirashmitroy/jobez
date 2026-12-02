from datetime import timedelta

import pytest
from django.utils import timezone
from freezegun import freeze_time

from apps.core.exceptions import LimitReached, NotAllowed, RuleBroken
from apps.core.models import AuditEntry
from apps.core.signals import profile_banned
from apps.notifications.models import Notification
from apps.trust.models import DeviceSighting, Flag, Report, Strike, TrackRecord
from apps.trust.selectors import compute_trust_tier
from apps.trust.services.devices import detect_shared_devices, record_sighting
from apps.trust.services.moderation import warn_contacts_of_banned
from apps.trust.services.ramp import check_and_count, ensure_not_restricted, record_application_velocity
from apps.trust.services.reports import create_report, report_priority
from apps.trust.services.risk import assess_content
from apps.trust.services.strikes import decide_appeal, expire_strikes, issue_strike, submit_appeal
from apps.users.tests.factories import make_profile


def established(**fields):
    profile = make_profile(**fields)
    profile.account.date_joined = timezone.now() - timedelta(days=30)
    profile.account.save()
    return profile


@pytest.mark.django_db
def test_scammer_application_is_blocked():
    sameer = make_profile(first_name="Sameer")

    result = assess_content(
        sameer,
        "APPLICATION",
        None,
        "Pay the registration fee, WhatsApp me on 98765 43210",
        {"quote_ratio": 0.9},
    )

    assert result.decision == "BLOCK"
    assert result.assessment.score == 66
    assert result.assessment.author == sameer


@pytest.mark.django_db
def test_clean_proposal_is_allowed():
    result = assess_content(established(), "APPLICATION", None, "I have 8 years of carpentry experience.")

    assert result.decision == "ALLOW"


@pytest.mark.django_db
def test_trust_tiers():
    assert compute_trust_tier(make_profile()) == "NEW"
    assert compute_trust_tier(established(phone_verified=False)) == "NEW"
    assert compute_trust_tier(established()) == "ESTABLISHED"
    assert compute_trust_tier(established(kyc_status="VERIFIED")) == "TRUSTED"
    proven = established()
    TrackRecord.objects.create(profile=proven, completed_projects=3, rating=4.2)
    assert compute_trust_tier(proven) == "TRUSTED"
    assert compute_trust_tier(established(standing="RESTRICTED")) == "RESTRICTED"


@pytest.mark.django_db
def test_ramp_limit_for_new_profile():
    profile = make_profile()
    for _ in range(5):
        check_and_count(profile, "apply")

    with pytest.raises(LimitReached, match="Daily limit reached"):
        check_and_count(profile, "apply")


@pytest.mark.django_db
def test_ramp_limit_grows_with_tier():
    profile = established(kyc_status="VERIFIED")

    for _ in range(50):
        check_and_count(profile, "apply")


@pytest.mark.django_db
def test_restricted_profile_is_refused_with_date():
    until = timezone.now() + timedelta(days=10)
    profile = make_profile(standing="RESTRICTED", restricted_until=until)

    with pytest.raises(NotAllowed, match="restricted until"):
        ensure_not_restricted(profile)


@pytest.mark.django_db
def test_velocity_opens_flag_and_holds_content():
    profile = established()
    for _ in range(11):
        record_application_velocity(profile)

    result = assess_content(profile, "PROJECT", None, "A clean project description.")

    assert Flag.objects.filter(profile=profile, kind="VELOCITY").count() == 1
    assert result.decision == "HOLD"


@pytest.mark.django_db
def test_report_priority_formula():
    assert report_priority("SCAM", 0.5, 0) == 60
    assert report_priority("SPAM", 1.0, 9) == 90


@pytest.mark.django_db
def test_report_rules():
    reporter = make_profile()
    target = make_profile(first_name="Target")
    create_report(reporter, target, "PROFILE", None, "SCAM", "asked for a fee")

    with pytest.raises(RuleBroken, match="already reported"):
        create_report(reporter, target, "PROFILE", None, "SCAM", "again")
    with pytest.raises(RuleBroken, match="yourself"):
        create_report(reporter, reporter, "PROFILE", None, "SPAM", "")


@pytest.mark.django_db
def test_second_report_on_target_gets_higher_priority():
    target = make_profile(first_name="Target")
    first = create_report(make_profile(), target, "PROFILE", None, "SPAM", "")
    second = create_report(make_profile(), target, "PROFILE", None, "SPAM", "")

    assert second.priority == first.priority + 10


@pytest.mark.django_db
def test_strike_ladder(django_capture_on_commit_callbacks):
    profile = make_profile()
    banned = []
    profile_banned.connect(lambda sender, profile, **kwargs: banned.append(profile.pk), weak=False)

    first = issue_strike(profile, "spam", None, None)
    second = issue_strike(profile, "spam again", None, None)
    profile.refresh_from_db()
    assert (first.level, second.level, profile.standing) == ("WARNING", "RESTRICTION", "RESTRICTED")

    with django_capture_on_commit_callbacks(execute=True):
        third = issue_strike(profile, "third time", None, None)
    profile.refresh_from_db()
    profile.account.refresh_from_db()
    assert third.level == "BAN"
    assert profile.standing == "BANNED"
    assert not profile.account.is_active
    assert banned == [profile.pk]
    assert AuditEntry.objects.filter(stream="trust", action="strike.issued").count() == 3


@pytest.mark.django_db
def test_confirmed_scam_report_bans_immediately():
    target = make_profile()
    report = create_report(make_profile(), target, "PROFILE", None, "SCAM", "")

    strike = issue_strike(target, "scam", report, None, confirmed_scam=True)

    report.refresh_from_db()
    assert strike.level == "BAN"
    assert report.status == "ACTIONED"


@pytest.mark.django_db
def test_appeal_overturn_restores_standing():
    profile = make_profile()
    issue_strike(profile, "one", None, None)
    restriction = issue_strike(profile, "two", None, None)
    appeal = submit_appeal(profile, restriction, "This was a misunderstanding.")

    decide_appeal(appeal, overturn=True, staff=None)

    profile.refresh_from_db()
    restriction.refresh_from_db()
    assert not restriction.is_active
    assert profile.standing == "NORMAL"


@pytest.mark.django_db
def test_appeal_only_once_and_within_window():
    profile = make_profile()
    strike = issue_strike(profile, "one", None, None)
    submit_appeal(profile, strike, "Please review.")

    with pytest.raises(RuleBroken, match="already appealed"):
        submit_appeal(profile, strike, "Again.")

    late = issue_strike(profile, "two", None, None)
    Strike.objects.filter(pk=late.pk).update(created_at=timezone.now() - timedelta(days=15))
    late.refresh_from_db()
    with pytest.raises(RuleBroken, match="14-day"):
        submit_appeal(profile, late, "Too late.")


@pytest.mark.django_db
def test_expired_restriction_returns_to_normal():
    profile = make_profile()
    issue_strike(profile, "one", None, None)
    issue_strike(profile, "two", None, None)

    with freeze_time(timezone.now() + timedelta(days=15)):
        expire_strikes()

    profile.refresh_from_db()
    assert profile.standing == "NORMAL"


@pytest.mark.django_db
def test_shared_device_flag():
    profiles = [make_profile() for _ in range(3)]
    for profile in profiles:
        record_sighting(profile, "same-device", "ip")

    assert detect_shared_devices() == 1
    assert detect_shared_devices() == 1
    flag = Flag.objects.get(kind="SHARED_DEVICE")
    assert flag.details["profile_ids"] == sorted(profile.pk for profile in profiles)
    assert DeviceSighting.objects.count() == 3


@pytest.mark.django_db
def test_warn_contacts_once():
    banned = make_profile()
    contact = make_profile()

    assert warn_contacts_of_banned(banned, [contact, banned]) == 1
    assert warn_contacts_of_banned(banned, [contact]) == 0
    assert Notification.objects.filter(recipient=contact, template_key="trust.ban_cascade").count() == 1


@pytest.mark.django_db
def test_sign_in_records_device(client_for, django_capture_on_commit_callbacks):
    from unittest import mock

    profile = make_profile()
    client = client_for(profile)
    claims = {"email": profile.account.email, "email_verified": True}
    with mock.patch("apps.users.google.id_token.verify_oauth2_token", return_value=claims):
        with django_capture_on_commit_callbacks(execute=True):
            client.post("/api/auth/google/", {"id_token": "x"}, format="json", HTTP_X_DEVICE_ID="device-1")

    assert DeviceSighting.objects.filter(profile=profile).count() == 1


@pytest.mark.django_db
def test_report_status_values():
    assert {choice for choice, _ in Report.Status.choices} == {"OPEN", "ACTIONED", "DISMISSED"}
