from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from freezegun import freeze_time

from apps.cases.models import Case, CaseEvidence, CaseLink, CaseSnapshot
from apps.cases.selectors.timeline import build_timeline
from apps.cases.services import evidence, flow
from apps.cases.services.evidence import stored_bytes_hash
from apps.cases.services.linked import linked_accounts
from apps.cases.tests.factories import SUMMARY, dispute_payload, engagement, make_investigator
from apps.chat.models import Message
from apps.chat.services import open_direct_chat, send_message
from apps.core.audit import verify_chain
from apps.core.models import AuditEntry
from apps.interactions.models import Application
from apps.notifications.models import Notification
from apps.ranking.models import PenaltyEvent, ProfileStats
from apps.trust.services.devices import record_sighting
from conftest import make_member

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def open_dispute(client_for, opener, application, capture, **overrides):
    with capture(execute=True):
        response = client_for(opener).post(
            "/api/cases/", dispute_payload(application, **overrides), format="json"
        )
    assert response.status_code == 201, response.content
    return Case.objects.get(pk=response.json()["id"])


@pytest.mark.django_db
def test_dispute_journey(client_for, django_capture_on_commit_callbacks):
    capture = django_capture_on_commit_callbacks
    client, neha, application = engagement()
    investigator = make_investigator()
    reviewer = make_investigator("Rao")
    conversation = open_direct_chat(application, client)[0]
    send_message(conversation, client, "I will pay once the shop opens.")

    case = open_dispute(client_for, neha, application, capture)
    assert case.number.startswith(f"CASE-{timezone.localdate().year}-")
    assert (case.status, case.assigned_to, case.priority) == ("TRIAGE", investigator, "HIGH")
    assert Notification.objects.filter(recipient=client, template_key="case.dispute_opened").exists()
    snapshot = CaseSnapshot.objects.get(case=case)
    assert snapshot.data["chat"][0]["body"] == "I will pay once the shop opens."

    flow.request_response(case, investigator)
    with freeze_time(timezone.now() + timedelta(hours=73)):
        flow.watch_deadlines()
    case.refresh_from_db()
    assert case.status == "INVESTIGATING"
    assert case.events.filter(kind="RESPONSE_MISSED").exists()

    evidence.add_statement(case, client.account, "Sorry, I was travelling.")
    with capture(execute=True):
        flow.decide(case, "FAVOUR_COMPLAINANT", "Work was delivered; payment is owed.", investigator)
    assert PenaltyEvent.objects.get(profile=client).kind == "LOST_DISPUTE"
    assert ProfileStats.objects.get(profile=client).penalty_points == 15

    flow.appeal(case, client, "I paid in cash.")
    with pytest.raises(Exception, match="different investigator"):
        flow.decide_appeal(case, investigator, "FAVOUR_RESPONDENT", "x")
    flow.decide_appeal(case, reviewer, "FAVOUR_COMPLAINANT", "No proof of cash payment.")
    case.refresh_from_db()
    assert case.status == "CLOSED"
    assert verify_chain(f"case:{case.pk}") is None
    assert AuditEntry.objects.filter(stream=f"case:{case.pk}").count() >= 6


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("setup", "message"),
    [
        ("pending", "Disputes need an accepted application."),
        ("stranger", "You can only dispute your own engagements."),
        ("old", "Disputes must be opened within 60 days."),
        ("short", "Describe what happened in at least 100 characters."),
        ("no_amount", "Enter the amount involved."),
    ],
)
def test_dispute_refusals(client_for, setup, message):
    client, neha, application = engagement(status="PENDING" if setup == "pending" else "ACCEPTED")
    opener = neha
    overrides = {}
    if setup == "old":
        Application.objects.filter(pk=application.pk).update(decided_at=timezone.now() - timedelta(days=61))
    if setup == "short":
        overrides["summary"] = "Too short."
    if setup == "no_amount":
        overrides["amount_involved"] = None
    response_client = client_for(make_member() if setup == "stranger" else opener)

    response = response_client.post("/api/cases/", dispute_payload(application, **overrides), format="json")

    if setup == "stranger":
        assert response.status_code == 400
        assert "application_id" in response.json()
    else:
        assert response.json() == {"detail": message}


@pytest.mark.django_db
def test_second_open_dispute_refused(client_for, django_capture_on_commit_callbacks):
    client, neha, application = engagement()
    open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)

    response = client_for(client).post("/api/cases/", dispute_payload(application), format="json")

    assert response.json() == {"detail": "A dispute is already open for this engagement."}


@pytest.mark.django_db
def test_scam_respondent_cannot_see_case(client_for, django_capture_on_commit_callbacks):
    victim = make_member()
    scammer = make_member()
    payload = {
        "kind": "SCAM",
        "category": "ADVANCE_FEE_FRAUD",
        "incident_date": str(timezone.localdate()),
        "amount_involved": "40000",
        "summary": SUMMARY,
        "respondent_id": scammer.pk,
    }
    with django_capture_on_commit_callbacks(execute=True):
        case_id = client_for(victim).post("/api/cases/", payload, format="json").json()["id"]

    assert client_for(scammer).get("/api/cases/").json() == []
    assert client_for(scammer).get(f"/api/cases/{case_id}/").status_code == 404
    assert not Notification.objects.filter(recipient=scammer, category="CASE").exists()
    assert Case.objects.get().legal_hold


@pytest.mark.django_db
def test_staff_only_items_never_reach_parties(client_for, django_capture_on_commit_callbacks):
    client, neha, application = engagement()
    case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)
    staff = make_investigator()
    evidence.add_statement(case, staff, "Internal: client has two prior disputes.", "STAFF_ONLY")
    evidence.add_evidence(
        case, staff, {"kind": "TEXT", "text": "internal note", "visibility": "STAFF_ONLY"}, "STAFF"
    )

    body = client_for(neha).get(f"/api/cases/{case.pk}/").json()

    text = str(body)
    assert "Internal" not in text and "internal note" not in text
    assert all(event["kind"] != "SNAPSHOT_TAKEN" for event in body["events"])


@pytest.mark.django_db
def test_evidence_hash_matches_stored_bytes(client_for, django_capture_on_commit_callbacks):
    client, neha, application = engagement()
    case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)

    with django_capture_on_commit_callbacks() as callbacks:
        response = client_for(neha).post(
            f"/api/cases/{case.pk}/evidence/",
            {
                "kind": "PAYMENT_PROOF",
                "transaction_ref": "UPI123",
                "file": SimpleUploadedFile("proof.pdf", PDF),
            },
            format="multipart",
        )

    item = CaseEvidence.objects.get(pk=response.json()["id"])
    assert item.sha256 == stored_bytes_hash(item)
    download_url = f"/api/cases/{case.pk}/evidence/{item.pk}/file/"
    assert client_for(client).get(download_url).status_code == 400
    for callback in callbacks:
        callback()
    assert client_for(client).get(download_url).status_code == 200


@pytest.mark.django_db
def test_snapshot_survives_message_deletion(client_for, django_capture_on_commit_callbacks):
    client, neha, application = engagement()
    conversation = open_direct_chat(application, client)[0]
    send_message(conversation, client, "Send the advance to my UPI.")
    case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)
    snapshot = CaseSnapshot.objects.get(case=case)
    before = snapshot.sha256

    Message.objects.all().delete()
    snapshot.refresh_from_db()

    assert snapshot.sha256 == before
    assert snapshot.data["chat"][0]["body"] == "Send the advance to my UPI."
    timeline = build_timeline(case, {"from_creation": True})
    assert any(item.source == "chat" for item in timeline)


@pytest.mark.django_db
def test_non_delivery_upheld_marks_abandoned_and_fraud_spawns_scam(
    client_for, django_capture_on_commit_callbacks
):
    client, neha, application = engagement()
    case = open_dispute(
        client_for, client, application, django_capture_on_commit_callbacks, category="NON_DELIVERY"
    )
    staff = make_investigator()

    with django_capture_on_commit_callbacks(execute=True):
        flow.decide(case, "FAVOUR_COMPLAINANT", "Nothing was delivered.", staff, fraud_suspected=True)

    application.refresh_from_db()
    assert application.outcome == "ABANDONED"
    spawned = CaseLink.objects.get(from_case=case)
    assert spawned.to_case.kind == "SCAM" and spawned.relation == "SPAWNED"


@pytest.mark.django_db
def test_withdraw_and_appeal_window(client_for, django_capture_on_commit_callbacks):
    client, neha, application = engagement()
    case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)

    assert client_for(neha).post(f"/api/cases/{case.pk}/withdraw/").json()["status"] == "CLOSED"
    assert Case.objects.get(pk=case.pk).outcome == "WITHDRAWN"


@pytest.mark.django_db
def test_decided_cases_close_after_appeal_window(client_for, django_capture_on_commit_callbacks):
    client, neha, application = engagement()
    case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)
    flow.decide(case, "NO_FAULT", "Misunderstanding.", make_investigator())

    with freeze_time(timezone.now() + timedelta(days=8)):
        assert flow.close_expired_decisions() == 1

    assert Case.objects.get(pk=case.pk).status == "CLOSED"


@pytest.mark.django_db
def test_critical_priority_for_flagged_respondent(client_for, django_capture_on_commit_callbacks):
    from apps.trust.services.ramp import open_flag

    victim = make_member()
    scammer = make_member()
    open_flag(scammer, "VELOCITY", {}, "v")
    payload = {
        "kind": "SCAM",
        "category": "OTHER",
        "incident_date": str(timezone.localdate()),
        "summary": SUMMARY,
        "respondent_id": scammer.pk,
    }

    with django_capture_on_commit_callbacks(execute=True):
        client_for(victim).post("/api/cases/", payload, format="json")

    case = Case.objects.get()
    assert case.priority == "CRITICAL"
    assert case.sla_due_at <= timezone.now() + timedelta(hours=4)


@pytest.mark.django_db
def test_linked_accounts_by_device():
    first, second = make_member(), make_member()
    record_sighting(first, "device-x", "ip-1")
    record_sighting(second, "device-x", "ip-2")

    links = linked_accounts([first])

    assert [(link.profile_id, link.reason) for link in links] == [(second.pk, "Shared device")]
