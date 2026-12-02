from apps.privacy.services import holds


def on_case_opened(sender, case, profile_ids, **kwargs):
    if case.legal_hold:
        holds.hold_for_case(case, profile_ids)


def on_case_parties_added(sender, case, profile_ids, **kwargs):
    if case.legal_hold:
        holds.hold_for_case(case, profile_ids)


def on_case_closed(sender, case, **kwargs):
    holds.schedule_case_release(case)
