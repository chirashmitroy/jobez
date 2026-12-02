from dataclasses import dataclass


@dataclass
class ClaimEvidence:
    payment_verified: bool
    all_communication_on_platform: bool
    respondent_fraud_confirmed: bool
    claimant_established: bool
    reported_within_72_hours: bool
    cybercell_complaint_filed: bool
    terms_recorded: bool


def recommended_payout_percent(evidence):
    percent = 40
    if evidence.payment_verified:
        percent += 15
    if evidence.all_communication_on_platform:
        percent += 10
    if evidence.respondent_fraud_confirmed:
        percent += 10
    if evidence.claimant_established:
        percent += 10
    if evidence.reported_within_72_hours:
        percent += 5
    if evidence.cybercell_complaint_filed:
        percent += 5
    if evidence.terms_recorded:
        percent += 5
    return min(percent, 100)
