from apps.core.exceptions import RuleBroken
from apps.core.hashing import salted_hash
from apps.privacy.models import PersonalDataAccess

REASON_CODES = ("SUPPORT_TICKET", "MODERATION", "VERIFICATION", "BILLING", "INVESTIGATION", "LEGAL", "OTHER")


def record_data_access(
    account, profile, page: str, ip: str, case=None, reason_code="", reason_text=""
) -> PersonalDataAccess:
    if case is None and reason_code not in REASON_CODES:
        raise RuleBroken("Choose a reason for opening this profile.")
    if reason_code == "OTHER" and not reason_text.strip():
        raise RuleBroken("Describe the reason for opening this profile.")
    return PersonalDataAccess.objects.create(
        account=account,
        profile=profile,
        case=case,
        reason_code=reason_code,
        reason_text=reason_text[:300],
        page=page[:120],
        ip_hash=salted_hash(ip),
    )
