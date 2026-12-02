import pytest

from apps.notifications.services import notify
from apps.users.tests.factories import make_profile


@pytest.mark.django_db
def test_list_shows_only_own_notifications(signed_in):
    notify(signed_in.profile, "chat.new_message", {"sender": "Neha"})
    notify(make_profile(first_name="Other"), "chat.new_message", {"sender": "X"})

    results = signed_in.get("/api/notifications/").json()["results"]

    assert [item["body"] for item in results] == ["Neha sent you a message."]


@pytest.mark.django_db
def test_filter_by_read_state(signed_in):
    read = notify(signed_in.profile, "chat.new_message", {"sender": "A"})
    notify(signed_in.profile, "chat.new_message", {"sender": "B"})
    signed_in.post("/api/notifications/read/", {"ids": [read.pk]}, format="json")

    unread = signed_in.get("/api/notifications/?is_read=false").json()["results"]

    assert [item["body"] for item in unread] == ["B sent you a message."]


@pytest.mark.django_db
def test_mark_all_read(signed_in):
    notify(signed_in.profile, "chat.new_message", {"sender": "A"})
    other = make_profile(first_name="Other")
    others = notify(other, "chat.new_message", {"sender": "A"})

    response = signed_in.post("/api/notifications/read/", {}, format="json")

    assert response.json() == {"updated": 1}
    others.refresh_from_db()
    assert not others.is_read


@pytest.mark.django_db
def test_notification_list_query_budget(signed_in, django_assert_max_num_queries):
    for index in range(30):
        notify(signed_in.profile, "chat.new_message", {"sender": index})

    with django_assert_max_num_queries(3):
        response = signed_in.get("/api/notifications/")

    assert len(response.json()["results"]) == 20
