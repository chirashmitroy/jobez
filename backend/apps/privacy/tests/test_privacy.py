import io
import json
import zipfile
from datetime import timedelta
from unittest import mock

import pytest
from django.core.cache import cache
from django.utils import timezone
from freezegun import freeze_time

from apps.cases.models import CaseSnapshot
from apps.cases.services import flow
from apps.cases.tests.factories import engagement, make_investigator
from apps.cases.tests.test_claims import SCAM_SUMMARY
from apps.cases.tests.test_disputes import open_dispute
from apps.chat.models import Message
from apps.chat.services import open_direct_chat, send_message
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.notifications.models import Notification
from apps.privacy.models import DataRequest, LegalHold, PrivacyNotice, RetentionRun
from apps.privacy.registry import REGISTRY
from apps.privacy.retention import apply_retention
from apps.privacy.services import access, breach, erasure, holds
from apps.privacy.services.consent import consent_cache_key
from apps.trust.models import DeviceSighting
from apps.users.models import Account, WorkArea
from apps.users.tests.factories import WorkAreaFactory, make_profile
from conftest import SignedInClient, make_member

GOOGLE_VERIFY = "apps.users.google.id_token.verify_oauth2_token"


def google_client(email, first_name="Meera"):
    client = SignedInClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf/")
    client.defaults["HTTP_X_CSRFTOKEN"] = client.cookies["csrftoken"].value
    claims = {"email": email, "email_verified": True, "given_name": first_name, "family_name": "Iyer"}
    with mock.patch(GOOGLE_VERIFY, return_value=claims):
        response = client.post("/api/auth/google/", {"id_token": "t"}, format="json")
    return client, response


def consent_body(version, adult=True, purposes=("ACCOUNT", "MARKETPLACE")):
    return {"notice_version": version, "age_confirmed": adult, "purposes": list(purposes)}


@pytest.mark.django_db
def test_consent_gate_blocks_until_notice_accepted():
    client, response = google_client("meera@example.com")
    body = response.json()
    assert body["consent_required"] is True
    version = body["notice"]["version"]

    blocked = client.get("/api/auth/me/")
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "Accept the privacy notice to continue."
    assert client.get("/api/privacy/info/").status_code == 200
    assert (
        client.post(
            "/api/auth/consent/", consent_body(version, purposes=["ACCOUNT"]), format="json"
        ).status_code
        == 400
    )

    accepted = client.post(
        "/api/auth/consent/",
        consent_body(version, purposes=["ACCOUNT", "MARKETPLACE", "LOCATION"]),
        format="json",
    )
    assert accepted.status_code == 200
    assert accepted.json()["consent_required"] is False
    assert client.get("/api/auth/me/").status_code == 200
    assert client.get("/api/me/consents/").json()["LOCATION"] is True


@pytest.mark.django_db
def test_under_18_is_refused_and_deactivated():
    client, response = google_client("teen@example.com")
    refused = client.post(
        "/api/auth/consent/", consent_body(response.json()["notice"]["version"], adult=False), format="json"
    )
    assert refused.status_code == 403
    assert "only for adults" in refused.json()["detail"]
    assert not Account.objects.get(email="teen@example.com").is_active
    assert google_client("teen@example.com")[1].status_code == 403


@pytest.mark.django_db
def test_new_notice_version_requires_consent_again(client_for):
    profile = make_member()
    client = client_for(profile)
    assert client.get("/api/auth/me/").status_code == 200
    PrivacyNotice.objects.update(is_current=False)
    PrivacyNotice.objects.create(
        version="2026-09",
        url="https://example.com/p",
        summary="v2",
        effective_at=timezone.now(),
        is_current=True,
    )
    cache.delete(consent_cache_key(profile.pk))
    assert client.get("/api/auth/me/").status_code == 403


@pytest.mark.django_db
def test_withdrawing_location_deletes_work_areas(client_for):
    profile = make_member()
    WorkAreaFactory(profile=profile)
    client = client_for(profile)
    assert (
        client.patch("/api/me/consents/", {"consents": {"LOCATION": False}}, format="json").status_code == 200
    )
    assert not WorkArea.objects.filter(profile=profile).exists()
    refused = client.patch("/api/me/consents/", {"consents": {"MARKETPLACE": False}}, format="json")
    assert refused.status_code == 400


@pytest.mark.django_db
def test_privacy_info_is_public(client):
    body = client.get("/api/privacy/info/").json()
    assert body["notice"]["version"] and body["grievance_officer"]["name"]
    assert {rule["key"] for rule in body["retention"]} >= {"chat_messages", "financial"}


@pytest.mark.django_db
def test_erasure_grace_and_cancellation(client_for):
    client, _ = google_client("ravi@example.com", "Ravi")
    profile = Account.objects.get(email="ravi@example.com").profile
    client.post(
        "/api/auth/consent/", consent_body(PrivacyNotice.objects.get(is_current=True).version), format="json"
    )
    with freeze_time(timezone.now() + timedelta(minutes=11)):
        stale = client_for(profile).post("/api/privacy/requests/", {"kind": "ERASURE"}, format="json")
    assert stale.status_code == 403

    created = client.post("/api/privacy/requests/", {"kind": "ERASURE"}, format="json")
    assert created.status_code == 201
    assert not Account.objects.get(pk=profile.account_id).is_active
    assert client.get("/api/auth/me/").status_code == 401

    again, signed_in = google_client("ravi@example.com", "Ravi")
    assert signed_in.status_code == 200 and signed_in.json()["erasure_pending"] is True
    assert again.get("/api/auth/me/").json()["detail"].startswith("Your account is scheduled for deletion")
    cancelled = again.post(f"/api/privacy/requests/{created.json()['id']}/cancel/")
    assert cancelled.json()["status"] == "CANCELLED"
    assert again.get("/api/auth/me/").status_code == 200

    second = again.post("/api/privacy/requests/", {"kind": "ERASURE"}, format="json")
    with freeze_time(timezone.now() + timedelta(days=31)):
        assert erasure.run_due_erasures() == 1
    profile.refresh_from_db()
    assert profile.full_name == "Deleted user" and profile.phone == ""
    assert Account.objects.get(pk=profile.account_id).email == f"deleted+{profile.account_id}@invalid.local"
    assert DataRequest.objects.get(pk=second.json()["id"]).status == "COMPLETED"
    assert google_client("ravi@example.com", "Ravi")[0].get("/api/auth/me/").status_code == 403


@pytest.mark.django_db
def test_erasure_with_legal_hold_waits_for_release(client_for, django_capture_on_commit_callbacks):
    client, neha, application = engagement()
    conversation = open_direct_chat(application, client)[0]
    send_message(conversation, client, "Pay me at my personal account.")
    case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)
    holds.place_hold(client, "Investigation", make_investigator(), case)

    request = DataRequest.objects.create(
        profile=client, kind="ERASURE", due_at=timezone.now(), grace_ends_at=timezone.now()
    )
    erasure.run_erasure(request)
    assert request.status == "ON_HOLD"
    assert Message.objects.get(sender=client).body == "Pay me at my personal account."

    with django_capture_on_commit_callbacks(execute=True):
        flow.withdraw(case, neha)
    hold = LegalHold.objects.get(profile=client)
    assert hold.release_after is not None
    with freeze_time(timezone.now() + timedelta(days=181)):
        holds.release_expired_holds()
        assert erasure.run_due_erasures() == 1
    request.refresh_from_db()
    assert request.status == "COMPLETED"
    assert Message.objects.get(sender=client).body == "[message deleted]"
    live = CaseSnapshot.objects.get(case=case, purged=False)
    redacted = next(item for item in live.data["profiles"] if item["id"] == client.pk)
    assert redacted["email"] == "[redacted]"
    assert CaseSnapshot.objects.get(case=case, purged=True).data == {}
    assert case.events.filter(kind="SNAPSHOT_REDACTED").exists()


@pytest.mark.django_db
def test_scam_cases_place_holds_automatically(client_for, django_capture_on_commit_callbacks):
    reporter = make_member()
    scammer = make_member(first_name="Scam")
    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(reporter).post(
            "/api/cases/",
            {
                "kind": "SCAM",
                "category": "PHISHING",
                "amount_involved": "5000.00",
                "incident_date": str(timezone.localdate()),
                "summary": SCAM_SUMMARY,
                "respondent_id": scammer.pk,
            },
            format="json",
        )
    assert response.status_code == 201, response.content
    assert set(LegalHold.objects.values_list("profile_id", flat=True)) == {reporter.pk, scammer.pk}


@pytest.mark.django_db
def test_export_contains_every_category_and_nothing_about_others(
    client_for, django_capture_on_commit_callbacks
):
    client, neha, application = engagement()
    conversation = open_direct_chat(application, client)[0]
    send_message(conversation, client, "Mine")
    send_message(conversation, neha, "Neha's private words")
    api = client_for(neha)
    with django_capture_on_commit_callbacks(execute=True):
        created = api.post("/api/privacy/requests/", {"kind": "ACCESS"}, format="json")
    assert created.status_code == 201
    assert api.post("/api/privacy/requests/", {"kind": "ACCESS"}, format="json").status_code == 400
    neha.account.last_login = timezone.now()
    neha.account.save()
    download = api.get(f"/api/privacy/requests/{created.json()['id']}/download/")
    assert download.status_code == 200
    archive = zipfile.ZipFile(io.BytesIO(b"".join(download.streaming_content)))
    assert {f"{entry['category']}.json" for entry in REGISTRY} | {"summary.html"} == set(archive.namelist())
    everything = "".join(archive.read(name).decode() for name in archive.namelist())
    assert "Neha's private words" in everything
    assert (
        "Mine" not in json.loads(archive.read("communications.json"))
        and client.account.email not in everything
    )


@pytest.mark.django_db
def test_retention_skips_held_profiles():
    kept = make_profile(first_name="Held")
    gone = make_profile(first_name="Free")
    with freeze_time(timezone.now() - timedelta(days=400)):
        for profile in (kept, gone):
            Notification.objects.create(
                recipient=profile, template_key="x", category="CHAT", title="t", body="b"
            )
            DeviceSighting.objects.create(
                profile=profile, device_hash=f"d{profile.pk}", last_seen=timezone.now()
            )
    holds.place_hold(kept, "Court order")

    dry = {run.rule.key: run.affected for run in apply_retention(dry_run=True)}
    assert dry["notifications"] == 1 and Notification.objects.count() == 2
    apply_retention()
    assert list(Notification.objects.values_list("recipient_id", flat=True)) == [kept.pk]
    assert list(DeviceSighting.objects.values_list("profile_id", flat=True)) == [kept.pk]
    assert (
        RetentionRun.objects.filter(dry_run=False).count()
        == RetentionRun.objects.filter(dry_run=True).count()
    )


@pytest.mark.django_db
def test_breach_notice_needs_two_people():
    owner = make_investigator("Pria")
    second = make_investigator("Om")
    affected = make_profile()
    incident = breach.record_breach(
        owner,
        {
            "detected_at": timezone.now(),
            "description": "Leaked export bucket",
            "severity": "HIGH",
            "affected_count": 1,
        },
    )
    breach.request_breach_notice(incident, owner, [affected.pk])
    with pytest.raises(NotAllowed):
        breach.approve_breach_notice(incident, owner)
    assert breach.approve_breach_notice(incident, second) == 1
    assert Notification.objects.filter(recipient=affected, template_key="privacy.breach_notice").exists()


@pytest.mark.django_db
def test_personal_data_access_needs_reason_outside_case():
    staff = make_investigator()
    profile = make_profile()
    with pytest.raises(RuleBroken):
        access.record_data_access(staff, profile, "profile_360", "10.0.0.1")
    row = access.record_data_access(staff, profile, "profile_360", "10.0.0.1", reason_code="SUPPORT_TICKET")
    assert row.ip_hash and row.ip_hash != "10.0.0.1"
