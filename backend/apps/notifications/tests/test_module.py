import json
import re
from pathlib import Path
from unittest import mock

import pytest
from django.conf import settings

from apps.core.exceptions import NotAllowed, RuleBroken
from apps.core.signing import signature_for
from apps.core.sms import last_dummy_sms
from apps.notifications.broadcasts import approve_broadcast, create_broadcast, send_due_broadcasts
from apps.notifications.defaults import DEFAULT_TEMPLATES, EXTRA_TEMPLATES
from apps.notifications.models import (
    Broadcast,
    Notification,
    NotificationDelivery,
    NotificationPreference,
    NotificationTemplate,
)
from apps.notifications.presence import socket_opened
from apps.notifications.services import notify, resend
from apps.users.tests.factories import make_profile

APPS_DIR = Path(__file__).resolve().parents[2]


@pytest.fixture
def sms_template(db):
    return NotificationTemplate.objects.create(
        key="test.marketplace_sms",
        category="MARKETPLACE",
        title_template="Hello",
        body_template="Hello $name",
        channels=["IN_APP", "REALTIME", "SMS"],
    )


def delivery(notification, channel):
    return NotificationDelivery.objects.get(notification=notification, channel=channel)


@pytest.mark.django_db
def test_every_notify_key_in_code_has_a_template():
    pattern = re.compile(r'notify\(\s*[^,]+,\s*"([a-z_.]+)"', re.MULTILINE)
    keys = set()
    for path in APPS_DIR.rglob("*.py"):
        if "tests" not in path.parts:
            keys |= set(pattern.findall(path.read_text()))

    assert keys
    assert keys <= set(DEFAULT_TEMPLATES) | set(EXTRA_TEMPLATES)
    assert set(NotificationTemplate.objects.values_list("key", flat=True)) >= keys


@pytest.mark.django_db
def test_each_channel_gets_a_delivery_row(profile, sms_template):
    notification = notify(profile, "test.marketplace_sms", {"name": "Asha"})

    channels = set(
        NotificationDelivery.objects.filter(notification=notification).values_list("channel", flat=True)
    )
    assert channels == {"IN_APP", "REALTIME", "SMS"}
    assert delivery(notification, "IN_APP").status == "SENT"


@pytest.mark.django_db
def test_muted_category_skips_sms(profile, sms_template):
    NotificationPreference.objects.create(profile=profile, category="MARKETPLACE", sms=False)

    notification = notify(profile, "test.marketplace_sms", {"name": "Asha"})

    assert delivery(notification, "SMS").status == "SKIPPED_MUTED"
    assert delivery(notification, "REALTIME").status != "SKIPPED_MUTED"


@pytest.mark.django_db
def test_mandatory_category_ignores_mutes(profile):
    NotificationPreference.objects.create(profile=profile, category="SECURITY", sms=False, realtime=False)

    notification = notify(profile, "security.otp", {}, {"phone": "+919812345678"}, sms_text="Code 123456")

    assert delivery(notification, "SMS").status == "SENT"
    assert delivery(notification, "REALTIME").status != "SKIPPED_MUTED"


@pytest.mark.django_db
def test_otp_body_is_masked_but_sms_carries_code(signed_in):
    signed_in.post("/api/me/phone/send-otp/", {"phone": "9812345678"}, format="json")

    notification = Notification.objects.get(template_key="security.otp")
    assert notification.body == "Your code is ******"
    assert re.search(r"\d{6}$", last_dummy_sms("+919812345678"))
    assert delivery(notification, "SMS").provider_ref == "dummy-+919812345678"


@pytest.mark.django_db
def test_realtime_delivered_only_with_open_socket(profile, sms_template, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        offline = notify(profile, "test.marketplace_sms", {"name": "A"})
    socket_opened(profile.pk)
    with django_capture_on_commit_callbacks(execute=True):
        online = notify(profile, "test.marketplace_sms", {"name": "B"})

    assert delivery(offline, "REALTIME").status == "SENT"
    assert delivery(online, "REALTIME").status == "DELIVERED"


@pytest.mark.django_db
def test_failed_sms_is_retried_three_times(profile, sms_template, django_capture_on_commit_callbacks):
    profile.phone = "+919812345678"
    profile.save()
    with mock.patch("apps.core.sms.DummySmsProvider.send", side_effect=RuleBroken("down")):
        with django_capture_on_commit_callbacks(execute=True):
            notification = notify(profile, "test.marketplace_sms", {"name": "A"})

    sms = delivery(notification, "SMS")
    assert (sms.status, sms.attempts, sms.error) == ("FAILED", 3, "down")


@pytest.mark.django_db
def test_sms_delivery_report_webhook(profile, sms_template, api_client, django_capture_on_commit_callbacks):
    profile.phone = "+919812345678"
    profile.save()
    with django_capture_on_commit_callbacks(execute=True):
        notification = notify(profile, "test.marketplace_sms", {"name": "A"})
    body = json.dumps({"message_id": "dummy-+919812345678", "status": "delivered"}).encode()

    response = api_client.post(
        "/api/notifications/sms/webhook/",
        data=body,
        content_type="application/json",
        HTTP_X_SMS_SIGNATURE=signature_for(body, settings.SMS_WEBHOOK_SECRET),
    )
    bad = api_client.post("/api/notifications/sms/webhook/", data=body, content_type="application/json")

    assert response.json() == {"updated": 1}
    assert bad.status_code == 400
    assert delivery(notification, "SMS").status == "DELIVERED"


@pytest.mark.django_db
def test_reading_marks_in_app_delivery_read(signed_in, sms_template):
    notification = notify(signed_in.profile, "test.marketplace_sms", {"name": "A"})

    signed_in.post("/api/notifications/read/", {"ids": [notification.pk]}, format="json")

    assert delivery(notification, "IN_APP").status == "READ"


@pytest.mark.django_db
def test_resend_creates_new_delivery(profile, sms_template):
    staff = make_profile(first_name="Support").account
    notification = notify(profile, "test.marketplace_sms", {"name": "A"})

    resend(notification, "REALTIME", staff)

    assert NotificationDelivery.objects.filter(notification=notification, channel="REALTIME").count() == 2


@pytest.mark.django_db
def test_preferences_api_keeps_mandatory_categories(signed_in):
    rows = {row["category"]: row for row in signed_in.get("/api/me/notification-preferences/").json()}
    refused = signed_in.patch(
        "/api/me/notification-preferences/", [{"category": "SECURITY", "sms": False}], format="json"
    )
    allowed = signed_in.patch(
        "/api/me/notification-preferences/", [{"category": "CHAT", "realtime": False}], format="json"
    )

    assert rows["SECURITY"]["mandatory"] is True
    assert refused.status_code == 400
    assert {row["category"]: row["realtime"] for row in allowed.json()}["CHAT"] is False


@pytest.mark.django_db
def test_broadcast_two_person_rule_and_send():
    author = make_profile(first_name="Author").account
    approver = make_profile(first_name="Approver").account
    recipients = [make_profile() for _ in range(3)]
    broadcast = create_broadcast(
        author, {"title": "Diwali hours", "body": "Support closes early.", "segment": "ALL"}
    )

    with pytest.raises(NotAllowed):
        approve_broadcast(broadcast, author)
    approve_broadcast(broadcast, approver)
    sent = send_due_broadcasts()

    broadcast.refresh_from_db()
    assert broadcast.status == "SENT"
    assert sent == broadcast.recipient_count == 5
    assert (
        Notification.objects.filter(broadcast=broadcast, recipient=recipients[0]).get().body
        == "Support closes early."
    )
    assert send_due_broadcasts() == 0


@pytest.mark.django_db
def test_broadcast_segment_by_plan():
    from apps.billing.tests.factories import give_active_plan

    author = make_profile().account
    approver = make_profile().account
    subscribed = make_profile()
    give_active_plan(subscribed, tier="INSURED")
    broadcast = create_broadcast(
        author,
        {
            "title": "For protected members",
            "body": "New guarantee terms.",
            "segment": "PLAN_TIER",
            "segment_value": "INSURED",
        },
    )
    approve_broadcast(broadcast, approver)

    send_due_broadcasts()

    assert list(Notification.objects.filter(broadcast=broadcast).values_list("recipient_id", flat=True)) == [
        subscribed.pk
    ]
    assert Broadcast.objects.get().recipient_count == 1
