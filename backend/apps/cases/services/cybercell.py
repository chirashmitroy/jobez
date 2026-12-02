import ipaddress
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import Group
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.utils import timezone

from apps.cases.models import (
    Case,
    CaseAccess,
    CaseStatement,
    CybercellAgency,
    CybercellOfficer,
    CybercellReferral,
    Visibility,
)
from apps.cases.pack_tasks import build_evidence_pack_task
from apps.cases.services.events import record_event
from apps.core.audit import append_audit
from apps.core.exceptions import NotAllowed, RuleBroken
from apps.core.hashing import salted_hash
from apps.core.permissions import has_role

CYBERCELL = "CYBERCELL"
INVESTIGATOR = "INVESTIGATOR"


def refer_case(
    case: Case, agency: CybercellAgency, staff, complaint_number="", fir_number=""
) -> CybercellReferral:
    if not has_role(staff, INVESTIGATOR):
        raise NotAllowed("Only investigators can refer cases to the cyber cell.")
    if not agency.is_active:
        raise RuleBroken("This agency is not active.")
    with transaction.atomic():
        referral = CybercellReferral.objects.create(
            case=case,
            agency=agency,
            complaint_number=complaint_number,
            fir_number=fir_number,
            referred_by=staff,
            access_expires_at=timezone.now() + timedelta(days=settings.CYBERCELL_ACCESS_DAYS),
        )
        Case.objects.filter(pk=case.pk).update(legal_hold=True)
        record_event(
            case, "REFERRED_TO_CYBERCELL", staff, {"agency": agency.name, "referral_id": referral.pk}
        )
        transaction.on_commit(lambda: build_evidence_pack_task.delay(referral.pk, staff.pk))
    return referral


def extend_access(referral: CybercellReferral, staff, days: int) -> CybercellReferral:
    if not has_role(staff, INVESTIGATOR) or referral.revoked_at:
        raise NotAllowed("This referral cannot be extended.")
    referral.access_expires_at = max(referral.access_expires_at, timezone.now()) + timedelta(days=days)
    referral.save(update_fields=["access_expires_at", "updated_at"])
    record_event(
        referral.case, "CYBERCELL_ACCESS_EXTENDED", staff, {"until": referral.access_expires_at.isoformat()}
    )
    return referral


def revoke_referral(referral: CybercellReferral, staff) -> CybercellReferral:
    if not has_role(staff, INVESTIGATOR):
        raise NotAllowed("Only investigators can revoke referrals.")
    referral.revoked_at = timezone.now()
    referral.save(update_fields=["revoked_at", "updated_at"])
    record_event(referral.case, "CYBERCELL_ACCESS_REVOKED", staff, {"referral_id": referral.pk})
    return referral


def add_officer(account, agency: CybercellAgency, expires_at, staff) -> CybercellOfficer:
    if expires_at <= timezone.now():
        raise RuleBroken("Officer access needs an expiry date in the future.")
    with transaction.atomic():
        officer, _ = CybercellOfficer.objects.update_or_create(
            account=account, defaults={"agency": agency, "expires_at": expires_at}
        )
        account.is_staff = True
        account.save(update_fields=["is_staff"])
        account.groups.add(Group.objects.get_or_create(name=CYBERCELL)[0])
        append_audit("staff", staff, "cybercell.officer_added", account, {"agency": agency.name})
    return officer


def expire_officers() -> int:
    expired = CybercellOfficer.objects.filter(expires_at__lte=timezone.now(), account__is_staff=True)
    count = 0
    for officer in expired.select_related("account"):
        account = officer.account
        account.groups.remove(*account.groups.filter(name=CYBERCELL))
        account.is_staff = False
        account.save(update_fields=["is_staff"])
        append_audit("staff", None, "cybercell.officer_expired", account, {"agency_id": officer.agency_id})
        count += 1
    return count


def ip_allowed(agency: CybercellAgency, ip: str) -> bool:
    if not agency.allowed_networks:
        return True
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(address in ipaddress.ip_network(network, strict=False) for network in agency.allowed_networks)


def active_officer(account, ip: str) -> CybercellOfficer | None:
    if not has_role(account, CYBERCELL):
        return None
    officer = (
        CybercellOfficer.objects.select_related("agency")
        .filter(account=account, expires_at__gt=timezone.now(), agency__is_active=True)
        .first()
    )
    if officer is None or not ip_allowed(officer.agency, ip):
        return None
    return officer


def officer_referrals(account, ip: str):
    officer = active_officer(account, ip)
    if officer is None:
        return CybercellReferral.objects.none()
    return CybercellReferral.objects.filter(
        Q(officer__isnull=True) | Q(officer=account),
        agency=officer.agency,
        revoked_at__isnull=True,
        access_expires_at__gt=timezone.now(),
    )


def officer_cases(account, ip: str):
    return (
        Case.objects.filter(referrals__in=officer_referrals(account, ip)).distinct().order_by("-created_at")
    )


def log_access(case: Case, account, role: str, action: str, ip: str) -> CaseAccess:
    access = CaseAccess.objects.create(
        case=case, account=account, role=role, action=action, ip_hash=salted_hash(ip)
    )
    if role == CYBERCELL:
        record_event(case, f"CYBERCELL_{action}", account, {"access_id": access.pk})
    return access


def officer_case(account, case_id: int, ip: str, action=CaseAccess.Action.VIEW) -> Case:
    case = officer_cases(account, ip).filter(pk=case_id).first()
    if case is None:
        raise Http404
    log_access(case, account, CYBERCELL, action, ip)
    return case


def officer_pack(account, case_id: int, ip: str) -> CybercellReferral:
    case = officer_case(account, case_id, ip, CaseAccess.Action.EXPORT)
    referral = (
        officer_referrals(account, ip).filter(case=case).exclude(pack="").order_by("-referred_at").first()
    )
    if referral is None:
        raise Http404
    return referral


def officer_note(account, case_id: int, ip: str, body: str) -> CaseStatement:
    case = officer_case(account, case_id, ip)
    with transaction.atomic():
        statement = CaseStatement.objects.create(
            case=case, author=account, visibility=Visibility.STAFF_ONLY, body=body
        )
        record_event(case, "CYBERCELL_NOTE", account, {"statement_id": statement.pk})
    return statement
