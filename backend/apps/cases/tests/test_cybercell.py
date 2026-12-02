import io
import zipfile
from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from django.http import Http404
from django.utils import timezone
from freezegun import freeze_time

from apps.cases.models import Case, CaseAccess, CaseStatement, CybercellAgency
from apps.cases.pack import verify_evidence_pack
from apps.cases.selectors.parties import party_view
from apps.cases.services import cybercell
from apps.cases.tests.factories import engagement, make_investigator
from apps.cases.tests.test_disputes import PDF, open_dispute
from apps.chat.services import open_direct_chat, send_message
from apps.core.exceptions import NotAllowed
from conftest import make_member

OFFICE_IP = "10.20.0.5"


def agency(name="Gujarat Cyber Crime Cell", networks=None):
    return CybercellAgency.objects.create(
        name=name, state="Gujarat", contact_email="cyber@example.gov.in", allowed_networks=networks or []
    )


def officer(of_agency, days=90, staff=None):
    account = make_member(first_name="Officer").account
    cybercell.add_officer(account, of_agency, timezone.now() + timedelta(days=days), staff)
    return account


@pytest.fixture
def referred(client_for, django_capture_on_commit_callbacks):
    client, neha, application = engagement()
    conversation = open_direct_chat(application, client)[0]
    send_message(conversation, client, '=HYPERLINK("http://evil") pay later')
    case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)
    upload = io.BytesIO(PDF)
    upload.name = "invoice.pdf"
    with django_capture_on_commit_callbacks(execute=True):
        client_for(neha).post(
            f"/api/cases/{case.pk}/evidence/", {"kind": "FILE", "file": upload}, format="multipart"
        )
    gujarat = agency(networks=["10.20.0.0/16"])
    investigator = make_investigator()
    with django_capture_on_commit_callbacks(execute=True):
        referral = cybercell.refer_case(case, gujarat, investigator, complaint_number="31209240012345")
    referral.refresh_from_db()
    return case, referral, gujarat, investigator


@pytest.mark.django_db
def test_pack_verifies_and_tampering_is_detected(referred, tmp_path):
    case, referral, _, _ = referred
    assert referral.pack_sha256 and Case.objects.get(pk=case.pk).legal_hold
    with referral.pack.open("rb") as handle:
        archive = handle.read()
    names = set(zipfile.ZipFile(io.BytesIO(archive)).namelist())
    expected = {"case_summary.pdf", "timeline.csv", "snapshot.json", "chat_transcript.pdf", "manifest.json"}
    assert expected | {"manifest.sig"} <= names
    assert any(name.startswith("evidence/") for name in names)
    assert verify_evidence_pack(io.BytesIO(archive)) == []
    timeline = zipfile.ZipFile(io.BytesIO(archive)).read("timeline.csv").decode()
    assert "'=HYPERLINK" in timeline and '"=HYPERLINK' not in timeline

    good = tmp_path / "pack.zip"
    good.write_bytes(archive)
    out = io.StringIO()
    call_command("verify_evidence_pack", str(good), stdout=out)
    assert "verified" in out.getvalue()

    tampered = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(archive)) as source, zipfile.ZipFile(tampered, "w") as target:
        for name in source.namelist():
            content = source.read(name)
            if name == "snapshot.json":
                content = content[:-1] + bytes([content[-1] ^ 1])
            target.writestr(name, content)
    bad = tmp_path / "bad.zip"
    bad.write_bytes(tampered.getvalue())
    with pytest.raises(CommandError, match="Hash mismatch: snapshot.json"):
        call_command("verify_evidence_pack", str(bad))


@pytest.mark.django_db
def test_officer_sees_only_referred_cases_of_own_agency(
    referred, client_for, django_capture_on_commit_callbacks
):
    case, referral, gujarat, _ = referred
    mine = officer(gujarat)
    outsider = officer(agency("Maharashtra Cyber"))
    client, neha, application = engagement()
    other_case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)

    assert list(cybercell.officer_cases(mine, OFFICE_IP)) == [case]
    assert cybercell.officer_case(mine, case.pk, OFFICE_IP) == case
    assert CaseAccess.objects.filter(case=case, account=mine, role="CYBERCELL", action="VIEW").exists()
    assert case.events.filter(kind="CYBERCELL_VIEW").exists()
    for account, case_id, ip in [
        (mine, other_case.pk, OFFICE_IP),
        (outsider, case.pk, OFFICE_IP),
        (mine, case.pk, "8.8.8.8"),
    ]:
        with pytest.raises(Http404):
            cybercell.officer_case(account, case_id, ip)

    assert cybercell.officer_pack(mine, case.pk, OFFICE_IP) == referral
    assert CaseAccess.objects.filter(case=case, account=mine, action="EXPORT").exists()
    note = cybercell.officer_note(mine, case.pk, OFFICE_IP, "FIR registered, need bank KYC.")
    assert note.visibility == "STAFF_ONLY"
    assert note not in party_view(case, case.complainant)["statements"]


@pytest.mark.django_db
def test_access_ends_on_expiry_and_revocation(referred):
    case, referral, gujarat, investigator = referred
    mine = officer(gujarat, days=30)
    with freeze_time(timezone.now() + timedelta(days=200)):
        with pytest.raises(Http404):
            cybercell.officer_case(mine, case.pk, OFFICE_IP)
    cybercell.extend_access(referral, investigator, 60)
    with freeze_time(timezone.now() + timedelta(days=31)):
        assert cybercell.expire_officers() == 1
    mine.refresh_from_db()
    assert not mine.is_staff and not mine.groups.filter(name="CYBERCELL").exists()

    second = officer(gujarat)
    assert cybercell.officer_case(second, case.pk, OFFICE_IP) == case
    cybercell.revoke_referral(referral, investigator)
    with pytest.raises(Http404):
        cybercell.officer_case(second, case.pk, OFFICE_IP)


@pytest.mark.django_db
def test_only_investigators_refer(referred):
    case, _, gujarat, _ = referred
    moderator = make_member().account
    moderator.groups.add(Group.objects.get_or_create(name="MODERATOR")[0])
    with pytest.raises(NotAllowed):
        cybercell.refer_case(case, gujarat, moderator)
    assert not CaseStatement.objects.filter(case=case, visibility="STAFF_ONLY").exists()
