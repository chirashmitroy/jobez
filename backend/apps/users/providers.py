from dataclasses import dataclass

from django.conf import settings

from apps.core.sandbox_client import sandbox_request, sandbox_url


@dataclass
class KycResult:
    status: str
    provider_ref: str
    verified_name: str


@dataclass
class GstinRecord:
    gstin: str
    active: bool
    trade_name: str


class KycProvider:
    def start(self, profile):
        raise NotImplementedError

    def complete(self, code):
        raise NotImplementedError


class GstinProvider:
    def lookup(self, gstin):
        raise NotImplementedError


class DummyKycProvider(KycProvider):
    def start(self, profile):
        return f"https://kyc.invalid/start?profile={profile.pk}"

    def complete(self, code):
        outcome, _, name = code.partition(":")
        if outcome == "verified":
            return KycResult("VERIFIED", "dummy-kyc-verified", name)
        return KycResult("FAILED", "dummy-kyc-failed", "")


class DummyGstinProvider(GstinProvider):
    def lookup(self, gstin):
        return GstinRecord(gstin=gstin, active=not gstin.endswith("Z9"), trade_name="Dummy Traders")


class SandboxKycProvider(KycProvider):
    def start(self, profile):
        return_url = f"{settings.FRONTEND_ORIGIN}/kyc/return"
        session = sandbox_request(
            "POST", "/sandbox/api/kyc/sessions/", {"name": profile.full_name, "return_url": return_url}
        )
        return sandbox_url(session["url"])

    def complete(self, code):
        result = sandbox_request("POST", "/sandbox/kyc/result/", {"code": code})
        return KycResult(result["status"], result["provider_ref"], result["verified_name"])


class SandboxGstinProvider(GstinProvider):
    def lookup(self, gstin):
        record = sandbox_request("GET", f"/sandbox/api/gstin/{gstin}/")
        return GstinRecord(
            gstin=record["gstin"], active=record["status"] == "Active", trade_name=record["trade_name"]
        )
