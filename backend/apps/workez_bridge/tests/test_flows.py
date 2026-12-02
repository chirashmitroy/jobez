import json
import time
from datetime import timedelta
from decimal import Decimal

import pytest
import requests
from django.core.cache import cache
from django.utils import timezone

from apps.billing.models import Product, Purchase, Subscription
from apps.billing.selectors import has_active_plan, in_grace
from apps.billing.services.lifecycle import cancel_for_ban
from apps.billing.services.subscriptions import start_subscription
from apps.billing.tests.factories import give_active_plan, give_billing_profile
from apps.billing.tests.helpers import pay
from apps.core.exceptions import RuleBroken
from apps.workez_bridge.models import OutboundEvent, WorkezQuote
from apps.workez_bridge.selectors import workspace_state
from apps.workez_bridge.services.events import MAX_ATTEMPTS, announce_expiries, deliver_event
from apps.workez_bridge.signing import event_signature
from apps.workez_bridge.tests.helpers import (
    WEBHOOK_SECRET,
    WORKSPACE,
    give_workspace_plan,
    signed_call,
    workez_plan,
)


@pytest.fixture(autouse=True)
def clear_replay_cache():
    cache.clear()


def checkout(payload):
    response = signed_call("POST", "/internal/workez/checkouts/", payload)
    assert response.status_code == 201, response.json()
    return response.json()


def delivered(sent):
    return [json.loads(call["body"]) for call in sent]


@pytest.mark.django_db
def test_workez_plan_paid_in_sandbox_sends_signed_webhook(profile, sent, django_capture_on_commit_callbacks):
    give_billing_profile(profile)
    workez_plan()
    body = checkout(
        {"kind": "PLAN", "profile_id": profile.pk, "workspace_ref": WORKSPACE, "plan_code": "workez_team_1m"}
    )

    with django_capture_on_commit_callbacks(execute=True):
        pay(body["checkout"]["order_id"], "evt_workez_1")

    call = sent[0]
    stamp = call["headers"]["X-FMC-Timestamp"]
    payload = json.loads(call["body"])
    assert call["url"] == "https://workez.test/api/hooks/fmc/"
    assert call["headers"]["X-FMC-Signature"] == event_signature(WEBHOOK_SECRET, stamp, call["body"])
    assert payload["type"] == "subscription.activated"
    assert payload["id"] == call["headers"]["X-FMC-Event-Id"]
    assert payload["data"]["subscription"]["status"] == "ACTIVE"
    assert payload["data"]["subscription"]["seats_total"] == 5
    assert OutboundEvent.objects.get().status == "SENT"


@pytest.mark.django_db
def test_workez_plan_is_not_a_marketplace_plan(profile):
    give_workspace_plan(profile)

    assert not has_active_plan(profile)


@pytest.mark.django_db
def test_workez_plan_needs_a_workspace(profile):
    give_billing_profile(profile)

    with pytest.raises(RuleBroken):
        start_subscription(profile, workez_plan())


@pytest.mark.django_db
def test_marketplace_checkout_refuses_workez_plans(signed_in):
    give_billing_profile(signed_in.profile)

    response = signed_in.post("/api/billing/subscriptions/", {"plan_id": workez_plan().pk}, format="json")

    assert response.status_code == 400


@pytest.mark.django_db
def test_two_workspaces_keep_separate_plans(profile):
    give_workspace_plan(profile, workspace_ref="first")
    give_workspace_plan(profile, tier="WORKEZ_SOLO", workspace_ref="second")

    assert workspace_state("first")["seats_total"] == 5
    assert workspace_state("second")["seats_total"] == 1


@pytest.mark.django_db
def test_paid_seats_add_to_the_workspace(profile, sent, django_capture_on_commit_callbacks):
    give_billing_profile(profile)
    subscription = give_workspace_plan(profile, days_left=20)
    body = checkout(
        {"kind": "WORKEZ_SEATS", "profile_id": profile.pk, "workspace_ref": WORKSPACE, "quantity": 3}
    )
    purchase = Purchase.objects.get(pk=body["purchase_id"])

    with django_capture_on_commit_callbacks(execute=True):
        pay(body["checkout"]["order_id"], "evt_seats")

    subscription.refresh_from_db()
    assert purchase.amount == Decimal("897.00")
    assert subscription.extra_seats == 3
    assert delivered(sent)[0]["type"] == "subscription.extras_changed"
    assert delivered(sent)[0]["data"]["subscription"]["seats_total"] == 8


@pytest.mark.django_db
def test_extras_need_an_active_workspace_plan(profile):
    give_billing_profile(profile)

    response = signed_call(
        "POST",
        "/internal/workez/checkouts/",
        {"kind": "WORKEZ_SPACES", "profile_id": profile.pk, "workspace_ref": WORKSPACE},
    )

    assert response.status_code == 400


def quote_payload(profile, **changes):
    payload = {
        "quote_ref": "q-1",
        "profile_id": profile.pk,
        "workspace_ref": WORKSPACE,
        "tier": "MEDIUM",
        "amount": "4999.00",
        "description": "Gift card plugin",
        "expires_at": (timezone.now() + timedelta(days=30)).isoformat(),
    }
    payload.update(changes)
    return payload


@pytest.mark.django_db
def test_plugin_build_is_paid_against_a_recorded_quote(profile, sent, django_capture_on_commit_callbacks):
    give_billing_profile(profile)
    assert signed_call("POST", "/internal/workez/quotes/", quote_payload(profile)).status_code == 201
    assert signed_call("POST", "/internal/workez/quotes/", quote_payload(profile)).status_code == 201
    body = checkout(
        {"kind": "PLUGIN_BUILD", "profile_id": profile.pk, "workspace_ref": WORKSPACE, "quote_ref": "q-1"}
    )

    with django_capture_on_commit_callbacks(execute=True):
        pay(body["checkout"]["order_id"], "evt_plugin")

    event = delivered(sent)[0]
    assert WorkezQuote.objects.count() == 1
    assert WorkezQuote.objects.get().paid_at is not None
    assert Purchase.objects.get().amount == Decimal("4999.00")
    assert event["type"] == "plugin_purchase.paid"
    assert event["data"]["quote_ref"] == "q-1"
    again = signed_call(
        "POST",
        "/internal/workez/checkouts/",
        {"kind": "PLUGIN_BUILD", "profile_id": profile.pk, "workspace_ref": WORKSPACE, "quote_ref": "q-1"},
        timestamp=int(time.time()) - 30,
    )
    assert again.status_code == 400, again.json()


@pytest.mark.django_db
def test_quote_cannot_move_to_another_workspace(profile):
    signed_call("POST", "/internal/workez/quotes/", quote_payload(profile))

    response = signed_call("POST", "/internal/workez/quotes/", quote_payload(profile, workspace_ref="other"))

    assert response.status_code == 400


@pytest.mark.django_db
def test_unknown_plugin_tier_is_refused(profile):
    response = signed_call("POST", "/internal/workez/quotes/", quote_payload(profile, tier="HUGE"))

    assert response.status_code == 400


@pytest.mark.django_db
def test_expired_quote_cannot_be_paid(profile):
    give_billing_profile(profile)
    expired = (timezone.now() - timedelta(minutes=1)).isoformat()
    signed_call("POST", "/internal/workez/quotes/", quote_payload(profile, expires_at=expired))

    response = signed_call(
        "POST",
        "/internal/workez/checkouts/",
        {"kind": "PLUGIN_BUILD", "profile_id": profile.pk, "workspace_ref": WORKSPACE, "quote_ref": "q-1"},
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_workez_plans_end_exactly_at_ends_at(profile, sent, django_capture_on_commit_callbacks):
    subscription = give_workspace_plan(profile)
    Subscription.objects.filter(pk=subscription.pk).update(ends_at=timezone.now() - timedelta(seconds=1))

    with django_capture_on_commit_callbacks(execute=True):
        first = announce_expiries()
    again = announce_expiries()

    assert workspace_state(WORKSPACE)["status"] == "EXPIRED"
    assert len(first) == 1
    assert again == []
    assert first[0].kind == "subscription.expired"


@pytest.mark.django_db
def test_cancelled_workez_plan_is_announced(profile, sent, django_capture_on_commit_callbacks):
    give_workspace_plan(profile)

    with django_capture_on_commit_callbacks(execute=True):
        cancel_for_ban(profile.pk)

    assert delivered(sent)[0]["type"] == "subscription.cancelled"
    assert delivered(sent)[0]["data"]["subscription"]["status"] == "CANCELLED"


@pytest.mark.django_db
def test_marketplace_plan_changes_are_not_sent(profile, sent, django_capture_on_commit_callbacks):
    give_active_plan(profile)

    with django_capture_on_commit_callbacks(execute=True):
        cancel_for_ban(profile.pk)

    assert sent == []
    assert not OutboundEvent.objects.exists()


@pytest.mark.django_db
def test_nothing_is_queued_without_a_webhook_url(settings, profile, django_capture_on_commit_callbacks):
    settings.WORKEZ_WEBHOOK_URL = ""
    give_workspace_plan(profile)

    with django_capture_on_commit_callbacks(execute=True):
        cancel_for_ban(profile.pk)

    assert not OutboundEvent.objects.exists()


@pytest.mark.django_db
def test_failed_delivery_backs_off_then_gives_up(profile, monkeypatch):
    def refuse(*args, **kwargs):
        raise requests.ConnectionError()

    monkeypatch.setattr("apps.workez_bridge.services.events.requests.post", refuse)
    event = OutboundEvent.objects.create(kind="subscription.activated", workspace_ref=WORKSPACE, subject_id=1)

    first_wait = deliver_event(event.pk)
    for _ in range(MAX_ATTEMPTS - 1):
        deliver_event(event.pk)

    event.refresh_from_db()
    assert first_wait == 30
    assert event.status == "FAILED"
    assert event.attempts == MAX_ATTEMPTS
    assert event.last_error == "ConnectionError"


@pytest.mark.django_db
def test_marketplace_plans_still_have_grace(profile):
    subscription = give_active_plan(profile)
    Subscription.objects.filter(pk=subscription.pk).update(ends_at=timezone.now() - timedelta(days=1))

    assert in_grace(profile)
    assert Subscription.objects.filter(plan__product=Product.MARKETPLACE).count() == 1
