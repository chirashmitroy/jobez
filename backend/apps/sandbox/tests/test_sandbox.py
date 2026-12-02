import re

import pytest
import requests

from apps.billing.models import Subscription, WebhookEvent
from apps.billing.tests.factories import plan_for
from apps.sandbox.models import SandboxWebhookDelivery
from conftest import SignedInClient, make_member


@pytest.fixture
def sandbox(settings, live_server):
    settings.PAYMENT_GATEWAY_CLASS = "apps.billing.gateways.SandboxGateway"
    settings.SANDBOX_BASE_URL = live_server.url
    settings.SANDBOX_APP_BASE_URL = live_server.url
    settings.CSRF_COOKIE_SECURE = False
    return live_server


def submit_form(session, url, data):
    page = session.get(url, timeout=10)
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text).group(1)
    return session.post(url, data={"csrfmiddlewaretoken": token, **data}, allow_redirects=False, timeout=10)


@pytest.mark.django_db(transaction=True)
def test_checkout_pay_webhook_activates_once(sandbox):
    profile = make_member()
    Subscription.objects.filter(profile=profile).delete()
    client = SignedInClient(enforce_csrf_checks=True).sign_in(profile)
    checkout = client.post(
        "/api/billing/subscriptions/", {"plan_id": plan_for("STANDARD").pk}, format="json"
    ).json()["checkout"]
    session = requests.Session()

    paid = submit_form(
        session, checkout["checkout_url"], {"method": "upi", "simulate": "success", "action": "pay"}
    )

    assert paid.status_code == 302
    assert "razorpay_signature=" in paid.headers["Location"]
    subscription = Subscription.objects.get(profile=profile)
    assert subscription.status == "ACTIVE"
    first_end = subscription.ends_at
    delivery = SandboxWebhookDelivery.objects.get(event="payment.captured")
    assert delivery.status == "delivered"

    payments_page = session.get(f"{sandbox.url}/sandbox/payments/", timeout=10)
    assert "Replay webhook" in payments_page.text
    replay = session.post(
        f"{sandbox.url}/sandbox/webhooks/{delivery.pk}/replay/",
        data={"csrfmiddlewaretoken": session.cookies["csrftoken"], "next": "/sandbox/payments/"},
        allow_redirects=False,
        timeout=10,
    )
    assert replay.status_code == 302
    subscription.refresh_from_db()
    assert subscription.ends_at == first_end
    assert WebhookEvent.objects.count() == 1
    assert SandboxWebhookDelivery.objects.filter(event="payment.captured", status="delivered").count() == 2


@pytest.mark.django_db(transaction=True)
def test_failed_payment_marks_subscription_failed(sandbox):
    profile = make_member()
    Subscription.objects.filter(profile=profile).delete()
    client = SignedInClient(enforce_csrf_checks=True).sign_in(profile)
    checkout = client.post(
        "/api/billing/subscriptions/", {"plan_id": plan_for("STANDARD").pk}, format="json"
    ).json()["checkout"]

    submit_form(requests.Session(), checkout["checkout_url"], {"method": "card", "action": "fail"})

    assert Subscription.objects.get(profile=profile).status == "FAILED"


@pytest.mark.django_db
def test_sandbox_api_requires_basic_auth(client):
    response = client.post("/sandbox/api/orders/", data="{}", content_type="application/json")

    assert response.status_code == 401


@pytest.mark.django_db
def test_sandbox_pages_show_banner(client):
    assert "SANDBOX — no real money or data" in client.get("/sandbox/").content.decode()


def code_from(response):
    return re.search(r"code=([^&]+)", response.headers["Location"]).group(1)


@pytest.mark.django_db(transaction=True)
def test_sandbox_kyc_round_trip(sandbox):
    from apps.users.providers import SandboxKycProvider

    profile = make_member(first_name="Riya", last_name="Mehta")
    provider = SandboxKycProvider()

    redirected = submit_form(requests.Session(), provider.start(profile), {"outcome": "verified"})
    result = provider.complete(code_from(redirected))

    assert (result.status, result.verified_name) == ("VERIFIED", "Riya Mehta")


@pytest.mark.django_db(transaction=True)
def test_sandbox_digilocker_round_trip(sandbox):
    from apps.verification.providers import SandboxDigiLockerProvider

    profile = make_member(first_name="Riya", last_name="Mehta")
    provider = SandboxDigiLockerProvider()
    session = requests.Session()
    authorize_url = provider.start(profile)
    consent = submit_form(
        session,
        authorize_url,
        {
            "step": "otp",
            "mobile": "9800000000",
            "otp": "123456",
            "redirect_uri": "http://localhost:3000/digilocker/return",
            "state": "1",
            "holder": "Riya Mehta",
        },
    )
    token = session.cookies["csrftoken"]
    allowed = session.post(
        authorize_url,
        data={
            "csrfmiddlewaretoken": token,
            "decision": "allow",
            "doc_ids": ["DL-DEGREE"],
            "state": "1",
            "redirect_uri": "http://localhost:3000/digilocker/return",
            "holder": "Riya Mehta",
        },
        allow_redirects=False,
        timeout=10,
    )

    documents = provider.fetch_documents(code_from(allowed))

    assert consent.status_code == 200
    assert [(item.doc_id, item.holder_name) for item in documents] == [("DL-DEGREE", "Riya Mehta")]


@pytest.mark.django_db(transaction=True)
def test_sandbox_gstin_and_sms(sandbox):
    from apps.core.sms import SandboxSmsProvider
    from apps.core.validators import gstin_check_character
    from apps.sandbox.models import SandboxSms
    from apps.users.providers import SandboxGstinProvider

    gstin = "24AAPFU0939F1Z" + gstin_check_character("24AAPFU0939F1Z")
    record = SandboxGstinProvider().lookup(gstin)
    message_id = SandboxSmsProvider().send("+919812345678", "Your code is 123456")

    assert record.active
    assert SandboxSms.objects.get(message_id=message_id).text == "Your code is 123456"


@pytest.mark.django_db(transaction=True)
def test_sandbox_assessment_result_reaches_app(sandbox, settings):
    from apps.market.tests.factories import SkillFactory, give_skill
    from apps.verification.models import SkillAssessment
    from apps.verification.providers import SandboxAssessmentProvider

    settings.ASSESSMENT_PROVIDER_CLASS = "apps.verification.providers.SandboxAssessmentProvider"
    profile = make_member()
    skill = SkillFactory(name="Python", slug="python")
    give_skill(profile, skill)
    provider_ref, test_url = SandboxAssessmentProvider().invite(profile, skill)
    assessment = SkillAssessment.objects.create(
        profile=profile,
        skill=skill,
        provider="sandbox-assessment",
        provider_ref=provider_ref,
        status="INVITED",
        funding="PURCHASE",
    )
    answers = {f"q{index}": "1" for index in range(10)}

    submit_form(requests.Session(), test_url, {"action": "submit", **answers})

    assessment.refresh_from_db()
    assert assessment.status == "COMPLETED"
    assert assessment.passed is True
