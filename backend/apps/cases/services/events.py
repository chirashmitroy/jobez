from apps.cases.models import Case, CaseEvent, Visibility
from apps.core.audit import append_audit


def record_event(
    case: Case, kind: str, actor=None, data: dict | None = None, visibility=Visibility.STAFF_ONLY
):
    event = CaseEvent.objects.create(
        case=case, kind=kind, actor=actor, data=data or {}, visibility=visibility
    )
    append_audit(f"case:{case.pk}", actor, kind, case, data or {})
    return event
