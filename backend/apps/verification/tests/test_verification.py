import json
from datetime import timedelta

import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from freezegun import freeze_time

from apps.billing.models import Purchase
from apps.billing.tests.factories import give_active_plan
from apps.core.models import AuditEntry
from apps.core.signing import signature_for
from apps.market.models import ProfileSkill
from apps.market.tests.factories import SkillFactory, give_skill
from apps.trust.models import Flag
from apps.verification.models import Credential, SkillAssessment, VerificationCase
from apps.verification.providers import assessment_signature
from apps.verification.services.cases import assign_case, decide_case
from apps.verification.services.credentials import revoke_credential
from conftest import make_member

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def make_credential(profile, skills=(), **fields):
    values = {
        "kind": "DEGREE",
        "title": "B.E. Civil",
        "issuer": "GTU",
        "year": 2018,
        "reference_contact": "r@x.in",
    }
    values.update(fields)
    credential = Credential.objects.create(profile=profile, **values)
    credential.skills.set(skills)
    return credential


def pay(client, order_id, event_id):
    body = json.dumps({"event_id": event_id, "order_id": order_id, "status": "paid"}).encode()
    return client.post(
        "/api/billing/webhook/",
        data=body,
        content_type="application/json",
        HTTP_X_DUMMY_SIGNATURE=signature_for(body, settings.PAYMENT_WEBHOOK_SECRET),
    )


def assessment_result(client, provider_ref, score, passed):
    body = json.dumps({"provider_ref": provider_ref, "score": score, "passed": passed}).encode()
    return client.post(
        "/api/assessments/webhook/",
        data=body,
        content_type="application/json",
        HTTP_X_ASSESSMENT_SIGNATURE=assessment_signature(body),
    )


@pytest.fixture
def insured_plus(client_for):
    profile = make_member(kyc_status="VERIFIED")
    give_active_plan(profile, tier="INSURED_PLUS", months=1)
    return client_for(profile)


@pytest.mark.django_db
def test_credential_upload_with_document(member_client):
    skill = SkillFactory()
    response = member_client.post(
        "/api/credentials/",
        {
            "kind": "DEGREE",
            "title": "B.E.",
            "issuer": "GTU",
            "year": 2018,
            "skill_ids": [skill.pk],
            "document": SimpleUploadedFile("degree.pdf", PDF),
        },
        format="multipart",
    )

    assert response.status_code == 201, response.content
    assert response.json()["level"] == "DOCUMENT"
    assert response.json()["skill_ids"] == [skill.pk]


@pytest.mark.django_db
def test_credential_upload_rejects_fake_pdf(member_client):
    response = member_client.post(
        "/api/credentials/",
        {
            "kind": "DEGREE",
            "title": "B.E.",
            "issuer": "GTU",
            "year": 2018,
            "document": SimpleUploadedFile("degree.pdf", b"MZ fake exe"),
        },
        format="multipart",
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_other_profiles_document_is_404(member_client):
    other = make_credential(make_member())

    assert member_client.get(f"/api/credentials/{other.pk}/document/").status_code == 404


@pytest.mark.django_db
def test_insured_plus_quota_then_purchase(insured_plus, api_client, django_capture_on_commit_callbacks):
    first = make_credential(insured_plus.profile)
    second = make_credential(insured_plus.profile, title="M.E.")

    funded = insured_plus.post(f"/api/credentials/{first.pk}/verify/").json()
    paid = insured_plus.post(f"/api/credentials/{second.pk}/verify/").json()

    assert funded["case"]["status"] == "QUEUED"
    assert funded["case"]["funding"] == "PLAN"
    assert funded["checkout"] is None
    assert paid["case"]["status"] == "AWAITING_PAYMENT"
    with django_capture_on_commit_callbacks(execute=True):
        pay(api_client, paid["checkout"]["order_id"], "evt_v1")
    assert VerificationCase.objects.get(pk=paid["case"]["id"]).status == "QUEUED"


@pytest.mark.django_db
def test_standard_plan_always_purchases(member_client):
    credential = make_credential(member_client.profile)

    body = member_client.post(f"/api/credentials/{credential.pk}/verify/").json()

    assert body["case"]["funding"] == "PURCHASE"
    assert Purchase.objects.get().amount == settings.VERIFICATION_PRICE


@pytest.mark.django_db
def test_verify_needs_document_or_reference(member_client):
    credential = make_credential(member_client.profile, reference_contact="")

    response = member_client.post(f"/api/credentials/{credential.pk}/verify/")

    assert response.json() == {"detail": "Add a document or a reference contact first."}


@pytest.mark.django_db
def test_manual_decision_verified_confirms_and_flags_skills(django_capture_on_commit_callbacks):
    from apps.core.signals import credential_verified

    profile = make_member()
    skill = SkillFactory()
    give_skill(profile, skill)
    credential = make_credential(profile, skills=[skill])
    case = VerificationCase.objects.create(
        credential=credential, method="MANUAL", status="QUEUED", funding="PLAN"
    )
    received = []
    credential_verified.connect(lambda sender, profile, **kwargs: received.append(profile.pk), weak=False)

    staff = make_member(first_name="Verifier").account
    assign_case(case, staff)
    with django_capture_on_commit_callbacks(execute=True):
        decide_case(case, "VERIFIED", "Registrar confirmed", staff)

    credential.refresh_from_db()
    profile_skill = ProfileSkill.objects.get(profile=profile, skill=skill)
    assert (credential.level, credential.badge) == ("CONFIRMED", "FMC_VERIFIED")
    assert profile_skill.has_document and profile_skill.level == "CONFIRMED"
    assert received == [profile.pk]
    assert AuditEntry.objects.filter(stream="verification", action="case.decided").exists()


@pytest.mark.django_db
def test_suspected_forgery_opens_flag():
    profile = make_member()
    case = VerificationCase.objects.create(
        credential=make_credential(profile), method="MANUAL", status="QUEUED", funding="PURCHASE"
    )

    decide_case(case, "REJECTED", "Format does not match issuer", None, suspected_forgery=True)

    assert Flag.objects.get(profile=profile).kind == "FORGED_DOCUMENT"


@pytest.mark.django_db
def test_revoke_returns_skill_to_self():
    profile = make_member()
    skill = SkillFactory()
    give_skill(profile, skill)
    credential = make_credential(profile, skills=[skill])
    case = VerificationCase.objects.create(
        credential=credential, method="MANUAL", status="QUEUED", funding="PLAN"
    )
    decide_case(case, "VERIFIED", "", None)

    revoke_credential(credential, None, "issuer withdrew")

    credential.refresh_from_db()
    assert (credential.level, credential.badge) == ("SELF", "NONE")
    assert ProfileSkill.objects.get(profile=profile, skill=skill).level == "SELF"


@pytest.mark.django_db
def test_digilocker_import_matches_names(member_client):
    member_client.post("/api/verification/digilocker/start/")
    callback = member_client.post(
        "/api/verification/digilocker/callback/", {"code": "dummy:Asha Patel"}, format="json"
    ).json()

    response = member_client.post(
        "/api/verification/digilocker/import/",
        {"token": callback["token"], "doc_ids": ["DL-DEGREE", "DL-OTHER"]},
        format="json",
    )

    body = response.json()
    assert len(body["imported"]) == 1
    assert body["refused"] == ["DL-OTHER"]
    credential = Credential.objects.get()
    assert (credential.level, credential.badge) == ("CONFIRMED", "DIGILOCKER")
    assert VerificationCase.objects.get().funding == "FREE"


@pytest.mark.django_db
def test_digilocker_import_needs_valid_token(member_client):
    response = member_client.post(
        "/api/verification/digilocker/import/", {"token": "expired", "doc_ids": ["DL-DEGREE"]}, format="json"
    )

    assert response.status_code == 400


@pytest.mark.django_db
def test_assessment_pass_sets_assessed_and_expiry_falls_back(insured_plus, api_client):
    skill = SkillFactory(is_technical=True)
    give_skill(insured_plus.profile, skill)

    body = insured_plus.post("/api/assessments/", {"skill_id": skill.pk}, format="json").json()
    assert body["assessment"]["status"] == "INVITED"
    provider_ref = SkillAssessment.objects.get().provider_ref
    assert assessment_result(api_client, provider_ref, 82, True).status_code == 200

    profile_skill = ProfileSkill.objects.get(profile=insured_plus.profile, skill=skill)
    assert profile_skill.level == "ASSESSED"
    with freeze_time(timezone.now() + timedelta(days=451)):
        assert profile_skill.level == "SELF"


@pytest.mark.django_db
def test_assessment_rules(member_client):
    soft = SkillFactory(is_technical=False)
    unclaimed = SkillFactory(is_technical=True)
    give_skill(member_client.profile, soft)

    not_technical = member_client.post("/api/assessments/", {"skill_id": soft.pk}, format="json")
    not_claimed = member_client.post("/api/assessments/", {"skill_id": unclaimed.pk}, format="json")

    assert not_technical.json() == {"detail": "Only technical skills can be assessed."}
    assert not_claimed.json() == {"detail": "Add this skill to your profile first."}


@pytest.mark.django_db
def test_failed_assessment_blocks_retry_for_30_days(insured_plus, api_client):
    skill = SkillFactory(is_technical=True)
    give_skill(insured_plus.profile, skill)
    insured_plus.post("/api/assessments/", {"skill_id": skill.pk}, format="json")
    assessment_result(api_client, SkillAssessment.objects.get().provider_ref, 40, False)

    retry = insured_plus.post("/api/assessments/", {"skill_id": skill.pk}, format="json")

    assert "30 days" in retry.json()["detail"]


@pytest.mark.django_db
def test_assessment_webhook_replay_and_bad_signature(insured_plus, api_client):
    skill = SkillFactory(is_technical=True)
    give_skill(insured_plus.profile, skill)
    insured_plus.post("/api/assessments/", {"skill_id": skill.pk}, format="json")
    assessment = SkillAssessment.objects.get()

    bad = api_client.post(
        "/api/assessments/webhook/",
        data=b'{"provider_ref": "x", "score": 99, "passed": true}',
        content_type="application/json",
        HTTP_X_ASSESSMENT_SIGNATURE="nope",
    )
    assessment_result(api_client, assessment.provider_ref, 70, True)
    assessment_result(api_client, assessment.provider_ref, 10, False)

    assessment.refresh_from_db()
    assert bad.status_code == 400
    assert (assessment.score, assessment.passed) == (70, True)
