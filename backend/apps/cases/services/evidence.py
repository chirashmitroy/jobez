import hashlib

from django.db import transaction

from apps.cases.models import Case, CaseEvidence, CaseStatement, Visibility
from apps.cases.scan_tasks import scan_case_evidence
from apps.cases.services.events import record_event
from apps.core.exceptions import RuleBroken

MAX_EVIDENCE_PER_PARTY = 30
CLOSED_STATUSES = (Case.Status.CLOSED,)


def file_sha256(uploaded_file) -> str:
    digest = hashlib.sha256()
    uploaded_file.seek(0)
    for chunk in uploaded_file.chunks():
        digest.update(chunk)
    uploaded_file.seek(0)
    return digest.hexdigest()


def text_sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def check_open(case: Case) -> None:
    if case.status in CLOSED_STATUSES:
        raise RuleBroken("This case is closed.")


def add_statement(case: Case, author, body: str, visibility=Visibility.PARTIES) -> CaseStatement:
    check_open(case)
    with transaction.atomic():
        statement = CaseStatement.objects.create(case=case, author=author, visibility=visibility, body=body)
        record_event(case, "STATEMENT_ADDED", author, {"statement_id": statement.pk}, visibility)
    return statement


def add_evidence(case: Case, submitter, data: dict, source=CaseEvidence.Source.PARTY) -> CaseEvidence:
    check_open(case)
    if source == CaseEvidence.Source.PARTY:
        submitted = CaseEvidence.objects.filter(case=case, submitted_by=submitter).count()
        if submitted >= MAX_EVIDENCE_PER_PARTY:
            raise RuleBroken(f"You can add up to {MAX_EVIDENCE_PER_PARTY} evidence items.")
    uploaded = data.get("file")
    with transaction.atomic():
        evidence = CaseEvidence.objects.create(
            case=case,
            submitted_by=submitter,
            source=source,
            kind=data["kind"],
            file=uploaded or "",
            file_name=uploaded.name[:150] if uploaded else "",
            link=data.get("link", ""),
            text=data.get("text", ""),
            transaction_ref=data.get("transaction_ref", ""),
            sha256=file_sha256(uploaded)
            if uploaded
            else text_sha256(data.get("text", "") + data.get("link", "")),
            visibility=data.get("visibility", Visibility.PARTIES),
        )
        record_event(
            case,
            "EVIDENCE_ADDED",
            submitter,
            {"evidence_id": evidence.pk, "sha256": evidence.sha256},
            evidence.visibility,
        )
        if uploaded:
            transaction.on_commit(lambda: scan_case_evidence.delay(evidence.pk))
    return evidence


def stored_bytes_hash(evidence: CaseEvidence) -> str:
    with evidence.file.open("rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def withdraw_evidence(evidence: CaseEvidence, actor) -> CaseEvidence:
    evidence.withdrawn = True
    evidence.save(update_fields=["withdrawn"])
    record_event(evidence.case, "EVIDENCE_WITHDRAWN", actor, {"evidence_id": evidence.pk})
    return evidence
