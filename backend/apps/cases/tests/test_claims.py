import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from apps.billing.models import LedgerEntry
from apps.billing.services.ledger import reserve_balance
from apps.billing.tests.factories import give_active_plan
from apps.cases.models import Case, CaseLink, Payout
from apps.cases.payout import ClaimEvidence, recommended_payout_percent
from apps.cases.services import assessment, flow, payouts
from apps.cases.tests.factories import make_investigator
from apps.chat.services import open_direct_chat, send_message
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.core.signing import signature_for
from apps.interactions.tests.factories import make_application
from apps.market.tests.factories import make_project
from apps.trust.models import Flag
from apps.trust.services.devices import record_sighting
from conftest import make_member

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
SCAM_SUMMARY = (
    "Sameer took a forty thousand rupee advance over UPI for the kitchen work and then stopped answering "
    "every message and call."
)
FLAGS = list(ClaimEvidence.__dataclass_fields__)


def insured_member(first_name, tier="INSURED_PLUS", days_old=200):
    profile = make_member(first_name=first_name, last_name="Rao")
    profile.account.date_joined = timezone.now() - timedelta(days=days_old)
    profile.account.save(update_fields=["date_joined"])
    profile.kyc_status = profile.KycStatus.VERIFIED
    profile.kyc_verified_at = timezone.now() - timedelta(days=120)
    profile.kyc_verified_name = f"{first_name} Rao"
    profile.save()
    subscription = give_active_plan(profile, tier, months=12)
    subscription.starts_at = timezone.now() - timedelta(days=100)
    subscription.save(update_fields=["starts_at"])
    return profile


def hired(client, provider, payment="50000.00", quote="40000.00"):
    project = make_project(client, payment_amount=payment)
    return make_application(project, provider, status="ACCEPTED", quoted_amount=quote)


def claim_form(application, respondent, **overrides):
    form = {
        "category": "ADVANCE_FEE_FRAUD",
        "incident_date": str(timezone.localdate() - timedelta(days=1)),
        "amount_involved": "40000.00",
        "summary": SCAM_SUMMARY,
        "application_id": application.pk,
        "respondent_id": respondent.pk,
        "transaction_ref": "UPI-4471-2210",
        "payment_proof": SimpleUploadedFile("proof.pdf", PDF, content_type="application/pdf"),
        "cybercell_ack_number": "31209240012345",
    }
    form.update(overrides)
    return {key: value for key, value in form.items() if value is not None}


def file_claim(client_for, claimant, form, capture):
    with capture(execute=True):
        return client_for(claimant).post("/api/claims/", form, format="multipart")


def approver(name):
    staff = make_investigator(name)
    staff.groups.add(Group.objects.get_or_create(name="CLAIMS_APPROVER")[0])
    return staff


def fund_reserve(amount="100000"):
    payouts.top_up_reserve(Decimal(amount), None, "Opening reserve")


@pytest.mark.parametrize(
    ("ticks", "percent"),
    [
        ({}, 40),
        ({"payment_verified": True}, 55),
        ({"payment_verified": True, "all_communication_on_platform": True}, 65),
        ({"respondent_fraud_confirmed": True, "claimant_established": True}, 60),
        ({"reported_within_72_hours": True, "cybercell_complaint_filed": True, "terms_recorded": True}, 55),
        (dict.fromkeys(FLAGS, True), 100),
    ],
)
def test_recommended_payout_percent_table(ticks, percent):
    evidence = ClaimEvidence(**{name: ticks.get(name, False) for name in FLAGS})
    assert recommended_payout_percent(evidence) == percent


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("setup", "message"),
    [
        ("standard", "You need an active protected plan on the incident date and today."),
        ("no_kyc", "Your identity (KYC) was not verified on the incident date."),
        ("old", "Claims must be filed within 30 days of the incident."),
        ("too_much", "The amount paid is more than the amount recorded in the project terms."),
        (
            "no_ack",
            "File a cyber crime complaint (cybercrime.gov.in or 1930) and enter the acknowledgement number.",
        ),
        ("stranger", "The loss must relate to a project or application on this platform."),
    ],
)
def test_claim_eligibility_refusals(client_for, django_capture_on_commit_callbacks, setup, message):
    kavita = insured_member("Kavita")
    sameer = make_member(first_name="Sameer")
    application = hired(kavita, sameer)
    overrides = {}
    if setup == "standard":
        kavita.subscriptions.filter(plan__tier="INSURED_PLUS").update(
            status="CANCELLED", cancel_reason="REFUNDED"
        )
    if setup == "no_kyc":
        kavita.kyc_verified_at = timezone.now()
        kavita.save()
        overrides["incident_date"] = str(timezone.localdate() - timedelta(days=3))
    if setup == "old":
        overrides["incident_date"] = str(timezone.localdate() - timedelta(days=31))
    if setup == "too_much":
        overrides["amount_involved"] = "60000.00"
    if setup == "no_ack":
        overrides["cybercell_ack_number"] = ""
    if setup == "stranger":
        overrides["respondent_id"] = make_member(first_name="Other").pk
        overrides["application_id"] = None
    response = file_claim(
        client_for, kavita, claim_form(application, sameer, **overrides), django_capture_on_commit_callbacks
    )
    assert response.status_code == 400, response.content
    assert message in json.dumps(response.json())


@pytest.mark.django_db
def test_claim_between_linked_accounts_is_refused_and_reported(
    client_for, django_capture_on_commit_callbacks
):
    kavita = insured_member("Kavita")
    sameer = make_member(first_name="Sameer")
    record_sighting(kavita, "shared-phone", "ip-1")
    record_sighting(sameer, "shared-phone", "ip-2")
    response = file_claim(
        client_for, kavita, claim_form(hired(kavita, sameer), sameer), django_capture_on_commit_callbacks
    )

    assert response.status_code == 400
    assert "This claim cannot be accepted." in json.dumps(response.json())
    assert not Case.objects.filter(kind="CLAIM").exists()
    scam = Case.objects.get(kind="SCAM", complainant=kavita)
    assert set(scam.linked_profiles.all()) == {kavita, sameer}
    assert Flag.objects.filter(profile=kavita, kind="SHARED_DEVICE").exists()


@pytest.mark.django_db
def test_four_eyes_and_reserve_rules(client_for, django_capture_on_commit_callbacks):
    kavita = insured_member("Kavita")
    sameer = make_member(first_name="Sameer")
    response = file_claim(
        client_for,
        kavita,
        claim_form(hired(kavita, sameer), sameer, amount_involved="10000.00"),
        django_capture_on_commit_callbacks,
    )
    case = Case.objects.get(pk=response.json()["id"])
    assessor = approver("Asha")
    first = approver("Bina")

    result = assessment.assess_claim(
        case, assessor, {"payment_verified": True}, "CLAIM_APPROVED", "Proof checked."
    )
    with pytest.raises(NotAllowed, match="different approver"):
        assessment.approve_claim(case, assessor)
    with pytest.raises(NotAllowed, match="Only claims approvers"):
        assessment.approve_claim(case, make_investigator("Ivy"))
    with pytest.raises(RuleBroken, match="guarantee reserve"):
        assessment.approve_claim(case, first)
    fund_reserve()
    with django_capture_on_commit_callbacks(execute=True):
        assessment.approve_claim(case, first)
    case.refresh_from_db()
    assert (case.status, case.outcome) == ("DECIDED", "CLAIM_APPROVED")
    assert Payout.objects.get(case=case).amount == result.approved_amount


@pytest.mark.django_db
def test_override_needs_reason(client_for, django_capture_on_commit_callbacks):
    kavita = insured_member("Kavita")
    sameer = make_member(first_name="Sameer")
    response = file_claim(
        client_for, kavita, claim_form(hired(kavita, sameer), sameer), django_capture_on_commit_callbacks
    )
    case = Case.objects.get(pk=response.json()["id"])
    with pytest.raises(RuleBroken, match="Explain why"):
        assessment.assess_claim(case, approver("Asha"), {}, "CLAIM_APPROVED", "ok", approved_percent=90)
    with pytest.raises(RuleBroken, match="between 40 and 100"):
        assessment.assess_claim(case, approver("Bina"), {}, "CLAIM_APPROVED", "ok", 30, "low")


def signed_post(client, body):
    raw = json.dumps(body).encode()
    return client.post(
        "/api/cases/payouts/webhook/",
        raw,
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE=signature_for(raw, "local-payout-webhook-secret"),
        HTTP_X_RAZORPAY_EVENT_ID=f"evt_{body['event']}",
    )


def payout_event(event, payout):
    entity = {
        "id": payout.gateway_payout_id,
        "amount": int(payout.amount * 100),
        "status": event.split(".")[1],
    }
    return {"event": event, "payload": {"payout": {"entity": entity}}}


@pytest.mark.django_db
@override_settings(PAYOUT_WEBHOOK_SECRET="local-payout-webhook-secret")
def test_scam_and_claim_journey(client, client_for, django_capture_on_commit_callbacks):
    capture = django_capture_on_commit_callbacks
    kavita = insured_member("Kavita")
    sameer = make_member(first_name="Sameer", last_name="Two")
    sameer_three = make_member(first_name="Sameer", last_name="Three")
    application = hired(kavita, sameer)
    conversation = open_direct_chat(application, kavita)[0]
    send_message(conversation, kavita, "Sending the advance now as agreed.")
    record_sighting(sameer, "device-77", "ip-a")
    record_sighting(sameer_three, "device-77", "ip-b")

    with capture(execute=True):
        scam_response = client_for(kavita).post(
            "/api/cases/",
            {
                "kind": "SCAM",
                "category": "ADVANCE_FEE_FRAUD",
                "summary": SCAM_SUMMARY,
                "incident_date": str(timezone.localdate() - timedelta(days=1)),
                "amount_involved": "40000.00",
                "respondent_id": sameer.pk,
                "application_id": application.pk,
                "cybercell_ack_number": "31209240012345",
            },
            format="json",
        )
    scam = Case.objects.get(pk=scam_response.json()["id"])
    form = claim_form(application, sameer)
    claim_fields = {
        key: form[key]
        for key in ("amount_involved", "transaction_ref", "payment_proof", "cybercell_ack_number")
    }
    with capture(execute=True):
        response = client_for(kavita).post(f"/api/cases/{scam.pk}/claim/", claim_fields, format="multipart")
    assert response.status_code == 201, response.content
    claim = Case.objects.get(pk=response.json()["id"])
    assert CaseLink.objects.filter(from_case=scam, to_case=claim, relation="SPAWNED").exists()

    investigator = make_investigator("Ivy")
    scam.linked_profiles.add(sameer_three)
    with capture(execute=True):
        flow.decide(scam, "FRAUD_CONFIRMED", "Advance taken, linked device account.", investigator)
    sameer.refresh_from_db()
    sameer_three.refresh_from_db()
    assert sameer.standing == sameer_three.standing == "BANNED"

    result = assessment.assess_claim(
        claim, approver("Asha"), {"payment_verified": True}, "CLAIM_APPROVED", "Payment and fraud confirmed."
    )
    assert result.recommended_percent == 100
    assert result.approved_amount == Decimal("40000")
    fund_reserve()
    assessment.approve_claim(claim, approver("Bina"))
    claim.refresh_from_db()
    assert claim.status == "DECISION_PENDING"
    with capture(execute=True):
        assessment.approve_claim(claim, approver("Chetan"))
    payout = Payout.objects.get(case=claim)
    assert (payout.status, payout.amount) == ("APPROVED", Decimal("40000"))

    refused = client_for(kavita).post(
        f"/api/cases/{claim.pk}/claim/beneficiary/",
        {"name": "Someone Else", "vpa": "other@okaxis"},
        format="json",
    )
    assert refused.status_code == 400
    with capture(execute=True):
        sent = client_for(kavita).post(
            f"/api/cases/{claim.pk}/claim/beneficiary/",
            {"name": "Kavita Rao", "vpa": "kavita@okaxis"},
            format="json",
        )
    assert sent.json()["status"] == "PROCESSING"
    assert sent.json()["masked_account"] == "ka***@okaxis"
    payout.refresh_from_db()

    assert (
        client.post("/api/cases/payouts/webhook/", b"{}", content_type="application/json").status_code == 400
    )
    assert signed_post(client, payout_event("payout.processed", payout)).status_code == 200
    assert signed_post(client, payout_event("payout.processed", payout)).status_code == 200
    payout.refresh_from_db()
    assert payout.status == "PAID"
    entries = LedgerEntry.objects.filter(kind="PAYOUT", reference_id=str(claim.pk))
    assert [entry.amount for entry in entries] == [Decimal("-40000.00")]
    assert reserve_balance() == Decimal("60000.00")


@pytest.mark.django_db
@override_settings(PAYOUTS_PAUSED=True)
def test_paused_payouts_wait(client_for, django_capture_on_commit_callbacks):
    kavita = insured_member("Kavita")
    sameer = make_member(first_name="Sameer")
    response = file_claim(
        client_for,
        kavita,
        claim_form(hired(kavita, sameer), sameer, amount_involved="9000.00"),
        django_capture_on_commit_callbacks,
    )
    case = Case.objects.get(pk=response.json()["id"])
    assessment.assess_claim(case, approver("Asha"), {}, "CLAIM_APPROVED", "ok")
    fund_reserve()
    assessment.approve_claim(case, approver("Bina"))
    payout = payouts.set_beneficiary(case, kavita, {"name": "Kavita Rao", "vpa": "kavita@okaxis"})
    assert payout.status == "APPROVED"
    with override_settings(PAYOUTS_PAUSED=False):
        assert payouts.release_paused_payouts() == 1


@pytest.mark.django_db
def test_recovery_reduces_eligible_amount_and_failed_payout(client_for, django_capture_on_commit_callbacks):
    kavita = insured_member("Kavita")
    sameer = make_member(first_name="Sameer")
    response = file_claim(
        client_for,
        kavita,
        claim_form(hired(kavita, sameer), sameer, amount_involved="9000.00"),
        django_capture_on_commit_callbacks,
    )
    case = Case.objects.get(pk=response.json()["id"])
    staff = approver("Asha")
    payouts.record_recovery(case, Decimal("4000"), staff, "Respondent returned part of the money.")
    assert assessment.eligible_amount(case) == Decimal("5000")

    assessment.assess_claim(case, staff, {}, "CLAIM_APPROVED", "ok")
    fund_reserve()
    with django_capture_on_commit_callbacks(execute=True):
        assessment.approve_claim(case, approver("Bina"))
        payout = payouts.set_beneficiary(case, kavita, {"name": "Kavita Rao", "vpa": "kavita@okaxis"})
    payouts.mark_failed(payout)
    assert Payout.objects.get(pk=payout.pk).status == "FAILED"
    assert not LedgerEntry.objects.filter(kind="PAYOUT").exists()
