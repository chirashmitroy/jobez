from apps.cases.models import Case
from apps.cases.services.cybercell import officer_cases
from apps.console.roles import (
    CLAIMS_APPROVER,
    CYBERCELL,
    FINANCE,
    INTERNAL_ROLES,
    INVESTIGATOR,
    MODERATOR,
    PRIVACY_OFFICER,
    SUPERADMIN,
    SUPPORT,
    VERIFIER,
)

PAGE_ROLES = {
    "dashboard": INTERNAL_ROLES,
    "profiles": [MODERATOR, SUPPORT, INVESTIGATOR],
    "profile_360": [MODERATOR, INVESTIGATOR, PRIVACY_OFFICER],
    "profile_summary": [SUPPORT],
    "moderation": [MODERATOR],
    "verification": [VERIFIER],
    "cases": [INVESTIGATOR, CLAIMS_APPROVER, CYBERCELL],
    "billing": [FINANCE],
    "notifications": [SUPPORT],
    "privacy": [PRIVACY_OFFICER],
    "config": [],
    "audit": [PRIVACY_OFFICER],
}

ACTION_ROLES = {
    "restrict": [MODERATOR],
    "ban": [MODERATOR],
    "lift": [MODERATOR],
    "extend_plan": [FINANCE],
    "hold": [PRIVACY_OFFICER, INVESTIGATOR],
    "decide": [INVESTIGATOR],
    "assess": [INVESTIGATOR],
    "approve": [CLAIMS_APPROVER],
    "reject_fraud": [INVESTIGATOR],
    "refer": [INVESTIGATOR],
    "note": [INVESTIGATOR, CYBERCELL],
    "snapshot": [INVESTIGATOR],
    "moderate": [MODERATOR],
    "escalate": [MODERATOR],
    "approve_refund": [FINANCE],
    "approve_broadcast": [SUPPORT],
    "resolve_request": [PRIVACY_OFFICER],
    "release_hold": [PRIVACY_OFFICER],
    "verify_audit": [PRIVACY_OFFICER],
}


def roles_of(account) -> set:
    if not (account and account.is_authenticated and account.is_active and account.is_staff):
        return set()
    return set(account.groups.values_list("name", flat=True))


def has_any_role(account, roles) -> bool:
    held = roles_of(account)
    if SUPERADMIN in held and CYBERCELL not in held:
        return True
    return bool(held & set(roles))


def can_view_page(account, page: str) -> bool:
    return has_any_role(account, PAGE_ROLES[page])


def can_do(account, action: str) -> bool:
    return has_any_role(account, ACTION_ROLES[action])


def is_cybercell_only(account) -> bool:
    return roles_of(account) == {CYBERCELL}


def visible_cases(account, ip: str):
    if has_any_role(account, [INVESTIGATOR, CLAIMS_APPROVER]):
        return Case.objects.all()
    if CYBERCELL in roles_of(account):
        return officer_cases(account, ip)
    return Case.objects.none()


def can_view_case(account, case: Case, ip: str) -> bool:
    return visible_cases(account, ip).filter(pk=case.pk).exists()


def can_decide_case(account, case: Case) -> bool:
    return can_do(account, "decide") and case.kind != Case.Kind.CLAIM


def can_approve_claim(account, case: Case) -> bool:
    return can_do(account, "approve") and case.kind == Case.Kind.CLAIM
