import json
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from django.conf import settings
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from apps.billing.models import Purchase, Subscription
from apps.billing.permissions import HasActivePlan
from apps.billing.selectors import has_active_plan
from apps.billing.services.subscriptions import add_months, start_purchase
from apps.billing.tests.factories import give_active_plan, give_billing_profile, plan_for
from apps.core.models import AuditEntry
from apps.core.signals import purchase_paid
from apps.core.signing import signature_for
from apps.users.tests.factories import make_profile


def post_webhook(client, payload, secret=None):
    body = json.dumps(payload).encode()
    signature = signature_for(body, secret or settings.PAYMENT_WEBHOOK_SECRET)
    return client.post(
        "/api/billing/webhook/", data=body, content_type="application/json", HTTP_X_DUMMY_SIGNATURE=signature
    )


def subscribe(client, plan):
    give_billing_profile(client.profile)
    response = client.post("/api/billing/subscriptions/", {"plan_id": plan.pk}, format="json")
    assert response.status_code == 201, response.content
    return response.json()


@pytest.mark.django_db
def test_plans_are_public(api_client):
    plan_for("STANDARD")

    response = api_client.get("/api/billing/plans/")

    assert response.status_code == 200
    assert response.json()[0]["tier"] == "STANDARD"


@pytest.mark.django_db
def test_insured_plan_requires_kyc(signed_in):
    give_billing_profile(signed_in.profile)
    response = signed_in.post(
        "/api/billing/subscriptions/", {"plan_id": plan_for("INSURED").pk}, format="json"
    )

    assert response.status_code == 400
    assert "KYC" in response.json()["detail"]


@pytest.mark.django_db
def test_insured_plan_allowed_after_kyc(client_for):
    client = client_for(make_profile(kyc_status="VERIFIED"))

    body = subscribe(client, plan_for("INSURED"))

    assert body["subscription"]["status"] == "PENDING"


@pytest.mark.django_db
def test_webhook_activates_subscription_once(signed_in, api_client):
    body = subscribe(signed_in, plan_for("STANDARD"))
    order_id = body["checkout"]["order_id"]
    payload = {"event_id": "evt_1", "order_id": order_id, "status": "paid", "fingerprint": "card-abc"}

    first = post_webhook(api_client, payload)
    subscription = Subscription.objects.get()
    first_end = subscription.ends_at
    replay = post_webhook(api_client, payload)

    subscription.refresh_from_db()
    assert first.status_code == 200
    assert replay.status_code == 200
    assert subscription.status == "ACTIVE"
    assert subscription.ends_at == first_end
    assert subscription.payment_fingerprint == "card-abc"
    assert AuditEntry.objects.filter(stream="billing", action="subscription.active").count() == 1
    assert has_active_plan(signed_in.profile)


@pytest.mark.django_db
def test_webhook_with_bad_signature_changes_nothing(signed_in, api_client):
    body = subscribe(signed_in, plan_for("STANDARD"))
    payload = {"event_id": "evt_1", "order_id": body["checkout"]["order_id"], "status": "paid"}

    response = post_webhook(api_client, payload, secret="wrong-secret")

    assert response.status_code == 400
    assert Subscription.objects.get().status == "PENDING"


@pytest.mark.django_db
def test_failed_payment_marks_subscription_failed(signed_in, api_client):
    body = subscribe(signed_in, plan_for("STANDARD"))

    post_webhook(
        api_client, {"event_id": "evt_9", "order_id": body["checkout"]["order_id"], "status": "failed"}
    )

    assert Subscription.objects.get().status == "FAILED"


@pytest.mark.django_db
def test_early_renewal_starts_when_current_period_ends(signed_in, api_client):
    current = give_active_plan(signed_in.profile, days_left=10)
    body = subscribe(signed_in, plan_for("STANDARD", 6))

    post_webhook(
        api_client, {"event_id": "evt_2", "order_id": body["checkout"]["order_id"], "status": "paid"}
    )

    renewal = Subscription.objects.exclude(pk=current.pk).get()
    assert renewal.starts_at == current.ends_at
    assert renewal.ends_at == add_months(current.ends_at, 6)


@pytest.mark.django_db
def test_plan_status_cache_is_cleared_on_activation(
    signed_in, api_client, django_capture_on_commit_callbacks
):
    assert not has_active_plan(signed_in.profile)
    body = subscribe(signed_in, plan_for("STANDARD"))

    with django_capture_on_commit_callbacks(execute=True):
        post_webhook(
            api_client, {"event_id": "evt_3", "order_id": body["checkout"]["order_id"], "status": "paid"}
        )

    assert has_active_plan(signed_in.profile)


@pytest.mark.django_db
def test_purchase_paid_sends_signal(api_client, profile, django_capture_on_commit_callbacks):
    received = []
    purchase_paid.connect(lambda sender, purchase, **kwargs: received.append(purchase.pk), weak=False)
    give_billing_profile(profile)
    purchase, checkout = start_purchase(profile, Purchase.Kind.VERIFICATION, Decimal("999.00"), target_id=5)

    with django_capture_on_commit_callbacks(execute=True):
        post_webhook(api_client, {"event_id": "evt_4", "order_id": checkout["order_id"], "status": "paid"})

    purchase.refresh_from_db()
    assert purchase.status == "PAID"
    assert received == [purchase.pk]


@pytest.mark.django_db
def test_subscriptions_list_is_own_only(signed_in):
    give_active_plan(signed_in.profile)
    give_active_plan(make_profile(first_name="Other"))

    assert len(signed_in.get("/api/billing/subscriptions/").json()) == 1


def test_add_months_clamps_to_month_end():
    assert add_months(datetime(2026, 1, 31, tzinfo=UTC), 1) == datetime(2026, 2, 28, tzinfo=UTC)
    assert add_months(datetime(2026, 11, 15, tzinfo=UTC), 6) == datetime(2027, 5, 15, tzinfo=UTC)


class GatedView(APIView):
    permission_classes = [HasActivePlan]

    def get(self, request):
        return Response({"ok": True})


def call_gated(profile):
    request = APIRequestFactory().get("/gated/")
    force_authenticate(request, user=profile.account)
    return GatedView.as_view()(request)


@pytest.mark.django_db
def test_gate_refuses_without_plan():
    response = call_gated(make_profile())

    assert response.status_code == 403
    assert response.data["detail"] == "An active plan is required."


@pytest.mark.django_db
def test_gate_refuses_without_verified_phone():
    profile = make_profile(phone_verified=False)
    give_active_plan(profile)

    response = call_gated(profile)

    assert response.data["detail"] == "Verify your phone number to continue."


@pytest.mark.django_db
def test_gate_allows_plan_and_phone():
    profile = make_profile()
    give_active_plan(profile)

    assert call_gated(profile).status_code == 200


@pytest.mark.django_db
def test_session_status_reports_plan(signed_in):
    give_active_plan(signed_in.profile)

    assert signed_in.get("/api/auth/me/").json()["has_active_plan"] is True
