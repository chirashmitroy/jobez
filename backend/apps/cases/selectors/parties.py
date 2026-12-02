from django.db.models import Q

from apps.cases.models import Case, CaseEvent, CaseEvidence, CaseStatement, Visibility
from apps.users.models import Profile


def cases_for_party(profile: Profile):
    visible = Q(complainant=profile) | Q(respondent=profile, kind=Case.Kind.DISPUTE)
    return Case.objects.filter(visible).order_by("-created_at")


def party_case(profile: Profile, case_id: int) -> Case | None:
    return cases_for_party(profile).select_related("complainant", "respondent").filter(pk=case_id).first()


def party_view(case: Case, profile: Profile) -> dict:
    evidence = CaseEvidence.objects.filter(case=case, visibility=Visibility.PARTIES, withdrawn=False)
    if case.kind != Case.Kind.DISPUTE:
        evidence = evidence.filter(submitted_by=profile.account)
    return {
        "case": case,
        "statements": list(
            CaseStatement.objects.filter(case=case, visibility=Visibility.PARTIES).order_by("created_at")
        ),
        "evidence": list(evidence.order_by("created_at")),
        "events": list(
            CaseEvent.objects.filter(case=case, visibility=Visibility.PARTIES).order_by("created_at")
        ),
    }
