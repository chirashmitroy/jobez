import json
from unittest import mock

import pytest
from asgiref.sync import async_to_sync, sync_to_async
from channels.testing import WebsocketCommunicator
from django.conf import settings
from rest_framework.test import APIClient

from apps.billing.tests.factories import plan_for
from apps.core.signing import signature_for
from apps.core.sms import last_dummy_sms
from apps.market.models import ProfileSkill
from apps.market.tests.factories import IndustryFactory, ProjectTypeFactory, SkillFactory
from apps.ranking.models import ApplicationScore, ProfileStats
from config.asgi import application as asgi_application

GOOGLE_VERIFY = "apps.users.google.id_token.verify_oauth2_token"


def sign_in(email, first_name, phone):
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf/")
    client.defaults["HTTP_X_CSRFTOKEN"] = client.cookies["csrftoken"].value
    claims = {"email": email, "email_verified": True, "given_name": first_name, "family_name": "Test"}
    with mock.patch(GOOGLE_VERIFY, return_value=claims):
        signed_in = client.post("/api/auth/google/", {"id_token": "t"}, format="json").json()
    assert signed_in["consent_required"] is True
    consent = {
        "notice_version": signed_in["notice"]["version"],
        "age_confirmed": True,
        "purposes": ["ACCOUNT", "MARKETPLACE"],
    }
    assert client.post("/api/auth/consent/", consent, format="json").status_code == 200
    assert client.post("/api/me/phone/send-otp/", {"phone": phone}, format="json").status_code == 200
    otp = last_dummy_sms(f"+91{phone}")[-6:]
    assert (
        client.post("/api/me/phone/verify/", {"phone": phone, "otp": otp}, format="json").status_code == 200
    )
    return client


def subscribe(client, plan, event_id):
    billing = {
        "legal_name": "Demo Buyer",
        "address_line": "12 CG Road",
        "city": "Ahmedabad",
        "state_code": "24",
        "pincode": "380009",
        "gstin": "",
    }
    assert client.put("/api/billing/profile/", billing, format="json").status_code == 200
    order_id = client.post("/api/billing/subscriptions/", {"plan_id": plan.pk}, format="json").json()[
        "checkout"
    ]["order_id"]
    body = json.dumps({"event_id": event_id, "order_id": order_id, "status": "paid"}).encode()
    signature = signature_for(body, settings.PAYMENT_WEBHOOK_SECRET)
    webhook = APIClient().post(
        "/api/billing/webhook/", data=body, content_type="application/json", HTTP_X_DUMMY_SIGNATURE=signature
    )
    assert webhook.status_code == 200
    assert client.get("/api/auth/me/").json()["has_active_plan"] is True


def post_project(client, carpentry):
    payload = {
        "title": "Cafe counter carpentry",
        "description": "Build a teak cafe counter with storage.",
        "project_type": ProjectTypeFactory().pk,
        "industry": IndustryFactory().pk,
        "work_mode": "ONSITE",
        "latitude": "23.036500",
        "longitude": "72.561100",
        "payment_amount": "80000",
        "mandatory_skill_ids": [carpentry.pk],
    }
    response = client.post("/api/projects/", payload, format="json")
    assert response.status_code == 201, response.content
    return response.json()["id"]


def prepare_worker(client, carpentry):
    client.post("/api/me/skills/", {"skill": carpentry.pk, "years_experience": "6"}, format="json")
    area = {"label": "Home", "latitude": "23.040000", "longitude": "72.560000", "radius_km": "10"}
    assert client.post("/api/me/work-areas/", area, format="json").status_code == 201


def live_message(owner, worker_cookie, conversation_id):
    headers = [(b"origin", b"http://testserver"), (b"cookie", f"access={worker_cookie}".encode())]
    socket = WebsocketCommunicator(asgi_application, "/ws/", headers=headers)

    async def exchange():
        connected, _ = await socket.connect()
        assert connected
        send = sync_to_async(owner.post)
        response = await send(
            f"/api/conversations/{conversation_id}/messages/", {"body": "Can you visit Monday?"}
        )
        assert response.status_code == 201
        received = await socket.receive_json_from(timeout=3)
        await socket.disconnect()
        return received

    return async_to_sync(exchange)()


def complete_and_review(owner, worker, project_id, application_id, owner_id, worker_id):
    outcomes = {
        "outcomes": [{"application_id": application_id, "outcome": "COMPLETED", "delivered_on_time": True}]
    }
    assert (
        owner.post(f"/api/projects/{project_id}/complete/", outcomes, format="json").json()["status"]
        == "COMPLETED"
    )
    review = owner.post(
        f"/api/projects/{project_id}/reviews/", {"reviewee_id": worker_id, "rating": 5}, format="json"
    )
    back = worker.post(
        f"/api/projects/{project_id}/reviews/", {"reviewee_id": owner_id, "rating": 5}, format="json"
    )
    assert review.status_code == back.status_code == 201


@pytest.mark.django_db(transaction=True)
def test_full_marketplace_journey():
    carpentry = SkillFactory(name="Carpentry", slug="carpentry")
    plan = plan_for("STANDARD")
    owner = sign_in("owner@example.com", "Omkar", "9812300001")
    subscribe(owner, plan, "evt_owner")
    project_id = post_project(owner, carpentry)

    worker = sign_in("worker@example.com", "Neha", "9812300002")
    subscribe(worker, plan, "evt_worker")
    prepare_worker(worker, carpentry)
    applied = worker.post(
        f"/api/projects/{project_id}/apply/",
        {"cover_note": "I build counters.", "quoted_amount": "78000"},
        format="json",
    )
    assert applied.status_code == 201
    application_id = applied.json()["id"]
    assert ApplicationScore.objects.get(application_id=application_id).eligible

    ranked = owner.get(f"/api/projects/{project_id}/applicants/").json()["results"]
    assert [item["application_id"] for item in ranked] == [application_id]
    assert (
        owner.patch(
            f"/api/applications/{application_id}/", {"status": "SHORTLISTED"}, format="json"
        ).status_code
        == 200
    )

    conversation_id = owner.post(f"/api/applications/{application_id}/chat/").json()["conversation_id"]
    received = live_message(owner, worker.cookies["access"].value, conversation_id)
    assert received["payload"]["body"] == "Can you visit Monday?"

    assert (
        owner.patch(f"/api/applications/{application_id}/", {"status": "ACCEPTED"}, format="json").status_code
        == 200
    )
    owner_id = owner.get("/api/auth/me/").json()["profile"]["id"]
    worker_id = worker.get("/api/auth/me/").json()["profile"]["id"]
    complete_and_review(owner, worker, project_id, application_id, owner_id, worker_id)

    stats = ProfileStats.objects.get(profile_id=worker_id)
    assert (stats.completed_count, stats.review_count, stats.on_time_count) == (1, 1, 1)
    assert ProfileSkill.objects.get(profile_id=worker_id, skill=carpentry).level == "PLATFORM"
    assert worker.get(f"/api/profiles/{worker_id}/").json()["completed_projects"] == 1
