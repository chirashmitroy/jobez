import pytest

from apps.notifications.models import Notification
from apps.notifications.services import mark_read, notify


@pytest.mark.django_db
def test_notify_renders_and_stores(profile):
    notification = notify(
        profile, "marketplace.new_application", {"applicant": "Riya", "project": "Showroom"}
    )

    assert notification.title == "New application"
    assert notification.body == "Riya applied to Showroom."
    assert notification.category == "MARKETPLACE"


@pytest.mark.django_db
def test_template_placeholders_are_not_code(profile):
    notification = notify(profile, "chat.new_message", {"sender": "${__class__} {0} %s"})

    assert notification.body == "${__class__} {0} %s sent you a message."


@pytest.mark.django_db
def test_dedupe_key_prevents_doubles(profile):
    first = notify(profile, "trust.ban_cascade", {}, {}, dedupe_key="ban:5")
    second = notify(profile, "trust.ban_cascade", {}, {}, dedupe_key="ban:5")

    assert first is not None
    assert second is None
    assert Notification.objects.count() == 1


@pytest.mark.django_db
def test_otp_body_is_masked(profile):
    assert notify(profile, "security.otp").body == "Your code is ******"


@pytest.mark.django_db
def test_mark_read_selected_and_all(profile):
    first = notify(profile, "chat.new_message", {"sender": "A"})
    notify(profile, "chat.new_message", {"sender": "B"})

    assert mark_read(profile, [first.pk]) == 1
    assert mark_read(profile, None) == 1
