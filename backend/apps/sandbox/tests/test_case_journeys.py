import io

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command

from apps.billing.models import CouponRedemption, CreditNote, Refund
from apps.cases.models import Case, CybercellReferral
from apps.console.roles import ALL_ROLES
from apps.ranking.models import PenaltyEvent
from apps.trust.models import Flag
from apps.users.models import Account, Profile


@pytest.mark.slow
@pytest.mark.django_db(transaction=True)
def test_seed_with_cases_runs_every_journey(settings):
    settings.DEBUG = True
    out = io.StringIO()
    call_command("seed_demo", "--with-cases", stdout=out)
    printed = out.getvalue()

    scam = Case.objects.get(kind="SCAM", complainant__first_name="Kavita")
    assert scam.outcome == "FRAUD_CONFIRMED"
    banned = Profile.objects.filter(first_name="Sameer", last_name__in=["Two", "Three"])
    assert {profile.standing for profile in banned} == {"BANNED"}
    claim = Case.objects.get(kind="CLAIM", complainant__first_name="Kavita")
    assert claim.claim_assessment.recommended_percent == 100
    assert claim.payouts.get().status == "PAID"
    assert CybercellReferral.objects.get(case=scam).pack_sha256

    dispute = Case.objects.get(kind="DISPUTE", complainant__first_name="Neha")
    assert dispute.events.filter(kind="RESPONSE_MISSED").exists()
    assert PenaltyEvent.objects.filter(profile=dispute.respondent, kind="LOST_DISPUTE").exists()

    assert "Claims must be filed within 30 days" in printed
    assert "This claim cannot be accepted" in printed
    assert Flag.objects.filter(profile__first_name="Pooja", kind="SHARED_DEVICE").exists()

    assert CreditNote.objects.filter(invoice__profile__first_name="Meera").exists()
    assert Refund.objects.filter(payment__profile__first_name="Tara", reason="Cooling-off refund").exists()
    assert Refund.objects.filter(payment__profile__first_name="Dev").exists()
    assert CouponRedemption.objects.filter(coupon__code="DEMO20").exists()
    assert "export COMPLETED, erasure RECEIVED (grace), erasure ON_HOLD (legal hold)" in printed

    staff_roles = set(Group.objects.filter(user__email__startswith="staff-").values_list("name", flat=True))
    assert staff_roles == set(ALL_ROLES) - {"CYBERCELL"}
    assert Account.objects.filter(groups__name="CYBERCELL", cybercell__isnull=False).exists()

    demo_case = io.StringIO()
    call_command("demo_case", claim.number, stdout=demo_case)
    assert "PAYOUT_PAID" in demo_case.getvalue()

    call_command("seed_demo", "--reset", "--with-cases", stdout=io.StringIO())
    assert Case.objects.filter(kind="CLAIM", complainant__first_name="Kavita").count() == 1
