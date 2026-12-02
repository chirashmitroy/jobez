from apps.core.exceptions import RuleBroken
from apps.privacy.models import PersonalDataAccess
from apps.privacy.services.access import record_data_access
from apps.users.models import Profile

SUPPORT_REASON = "SUPPORT_TICKET"


def record_support_access(data: dict) -> PersonalDataAccess:
    staff = Profile.objects.select_related("account").filter(pk=data["staff_profile_id"]).first()
    if staff is None or not staff.account.is_staff:
        raise RuleBroken("Only platform staff can open a workspace.")
    owner = Profile.objects.filter(pk=data["owner_profile_id"]).first()
    return record_data_access(
        staff.account,
        owner,
        f"workez:{data['page']}",
        "",
        reason_code=SUPPORT_REASON,
        reason_text=f"Work-Ez workspace {data['workspace_ref']}: {data['reason']}",
    )
