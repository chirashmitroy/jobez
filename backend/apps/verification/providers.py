import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from urllib.parse import urlencode

from django.conf import settings

from apps.core.exceptions import RuleBroken
from apps.core.sandbox_client import sandbox_request, sandbox_url


@dataclass
class IssuedDocument:
    doc_id: str
    kind: str
    title: str
    issuer: str
    year: int
    holder_name: str


@dataclass
class AssessmentResult:
    provider_ref: str
    score: float
    passed: bool


class CredentialProvider:
    def start(self, profile):
        raise NotImplementedError

    def fetch_documents(self, code):
        raise NotImplementedError


class AssessmentProvider:
    name = "assessment"

    def invite(self, profile, skill):
        raise NotImplementedError

    def parse_result(self, request):
        raise NotImplementedError


class DummyCredentialProvider(CredentialProvider):
    def start(self, profile):
        return f"https://digilocker.invalid/authorize?state={profile.pk}"

    def fetch_documents(self, code):
        _, _, holder = code.partition(":")
        return [
            IssuedDocument(
                "DL-DEGREE",
                "DEGREE",
                "B.Tech Civil Engineering",
                "Gujarat Technological University",
                2019,
                holder,
            ),
            IssuedDocument("DL-XII", "CERTIFICATE", "Class XII Marksheet", "GSHSEB", 2015, holder),
            IssuedDocument("DL-OTHER", "CERTIFICATE", "Diploma in Design", "NID", 2018, "Someone Else"),
        ]


def assessment_signature(raw_body: bytes) -> str:
    return hmac.new(settings.ASSESSMENT_WEBHOOK_SECRET.encode(), raw_body, hashlib.sha256).hexdigest()


def parse_signed_result(request) -> AssessmentResult:
    signature = request.headers.get("X-Assessment-Signature", "")
    if not hmac.compare_digest(assessment_signature(request.body), signature):
        raise RuleBroken("Invalid webhook signature.")
    try:
        payload = json.loads(request.body)
        return AssessmentResult(
            str(payload["provider_ref"]), float(payload["score"]), bool(payload["passed"])
        )
    except (ValueError, KeyError, TypeError) as error:
        raise RuleBroken("Malformed webhook.") from error


class DummyAssessmentProvider(AssessmentProvider):
    name = "dummy-assessment"

    def invite(self, profile, skill):
        provider_ref = f"assess_{uuid.uuid4().hex[:16]}"
        return provider_ref, f"https://assessments.invalid/test/{provider_ref}"

    def parse_result(self, request):
        return parse_signed_result(request)


class SandboxAssessmentProvider(AssessmentProvider):
    name = "sandbox-assessment"

    def invite(self, profile, skill):
        payload = {"skill": skill.slug, "candidate": profile.full_name}
        test = sandbox_request("POST", "/sandbox/api/assessments/invite/", payload)
        return test["provider_ref"], sandbox_url(test["test_url"])

    def parse_result(self, request):
        return parse_signed_result(request)


class SandboxDigiLockerProvider(CredentialProvider):
    def start(self, profile):
        query = urlencode(
            {
                "client_id": settings.SANDBOX_KEY_ID,
                "redirect_uri": f"{settings.FRONTEND_ORIGIN}/digilocker/return",
                "state": profile.pk,
                "holder": profile.full_name,
            }
        )
        return sandbox_url(f"/sandbox/digilocker/authorize/?{query}")

    def fetch_documents(self, code):
        token = sandbox_request("POST", "/sandbox/digilocker/token/", {"code": code})["access_token"]
        items = sandbox_request("GET", "/sandbox/digilocker/files/", token=token)["items"]
        return [
            IssuedDocument(
                item["doc_id"], item["kind"], item["title"], item["issuer"], item["year"], item["holder_name"]
            )
            for item in items
        ]
