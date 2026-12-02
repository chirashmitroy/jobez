import secrets
from dataclasses import asdict

from django.core.cache import cache
from django.db import transaction

from apps.core.exceptions import RuleBroken
from apps.core.providers import get_provider
from apps.users.models import Profile
from apps.users.services.kyc import names_match
from apps.verification.models import Credential, Funding, VerificationCase
from apps.verification.services.cases import audit_case
from apps.verification.services.credentials import mark_confirmed

DOCUMENTS_SECONDS = 600
KIND_MAP = {"DEGREE": Credential.Kind.DEGREE, "CERTIFICATE": Credential.Kind.CERTIFICATE}


def provider():
    return get_provider("CREDENTIAL_PROVIDER_CLASS")


def start_digilocker(profile: Profile) -> str:
    return provider().start(profile)


def fetch_documents(profile: Profile, code: str) -> tuple[str, list]:
    documents = [asdict(document) for document in provider().fetch_documents(code)]
    token = secrets.token_urlsafe(24)
    cache.set(f"digilocker:{profile.pk}:{token}", documents, DOCUMENTS_SECONDS)
    return token, documents


def import_document(profile: Profile, document: dict) -> Credential:
    credential, _ = Credential.objects.update_or_create(
        profile=profile,
        external_ref=f"digilocker:{document['doc_id']}",
        defaults={
            "kind": KIND_MAP.get(document["kind"], Credential.Kind.CERTIFICATE),
            "title": document["title"][:150],
            "issuer": document["issuer"][:150],
            "year": document["year"],
        },
    )
    case = VerificationCase.objects.create(
        credential=credential,
        method=VerificationCase.Method.DIGILOCKER,
        status=VerificationCase.Status.VERIFIED,
        funding=Funding.FREE,
    )
    audit_case(case, profile.account, "case.digilocker_verified")
    mark_confirmed(credential, Credential.Badge.DIGILOCKER, profile.account, case)
    return credential


def import_documents(profile: Profile, token: str, doc_ids: list) -> dict:
    documents = cache.get(f"digilocker:{profile.pk}:{token}")
    if documents is None:
        raise RuleBroken("Your DigiLocker session expired. Connect again.")
    chosen = [document for document in documents if document["doc_id"] in set(doc_ids)]
    imported, refused = [], []
    with transaction.atomic():
        for document in chosen:
            if not names_match(profile.full_name, document["holder_name"]):
                refused.append(document["doc_id"])
                continue
            imported.append(import_document(profile, document).pk)
    return {"imported": imported, "refused": refused}
