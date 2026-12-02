from datetime import timedelta
from decimal import Decimal

from django.core.files.base import ContentFile
from django.utils import timezone

from apps.billing.models import Subscription
from apps.cases.models import Case, CybercellAgency
from apps.cases.services import assessment, claims, cybercell, flow, payouts
from apps.cases.services.evidence import add_statement
from apps.cases.services.opening import add_linked_profiles, open_case
from apps.chat.services import open_direct_chat, send_message
from apps.core.exceptions import RuleBroken
from apps.interactions.services import apply_to_project, decide_application
from apps.market.models import Project
from apps.sandbox.demo.people import give_plan, make_person
from apps.trust.services.devices import record_sighting

PROOF_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
CYBERCELL_ACK = "31209240099871"
SCAM_SUMMARY = (
    "After I accepted his proposal he asked for an advance for material on UPI. I paid 40,000 rupees and "
    "since then he does not answer calls or messages and his number is switched off."
)
DISPUTE_SUMMARY = (
    "I finished the showroom shelving on time and shared photos. The client has not paid the agreed final "
    "amount and stopped answering after the handover."
)


def proof_file(name: str) -> ContentFile:
    return ContentFile(PROOF_PDF, name=name)


def engagement(lookups, owner, worker, title, amount, quote):
    project = Project.objects.create(
        owner=owner,
        title=title,
        description=f"{title} for a family home in Ahmedabad.",
        project_type=lookups["types"]["Interior Fit-out"],
        industry=lookups["industries"]["Real Estate"],
        deadline=timezone.localdate() + timedelta(days=30),
        work_mode=Project.WorkMode.REMOTE,
        payment_amount=amount,
        payment_terms="Material advance agreed in the terms; balance on completion.",
    )
    data = {
        "cover_note": "I can start this week with my own team.",
        "quoted_amount": quote,
        "timeline_days": 20,
    }
    application = apply_to_project(worker, project, data)
    return decide_application(application, "ACCEPTED", owner)


def insured_client(key, first, last):
    profile = make_person(key, first, last, days_old=300, kyc=True, plan=False)
    subscription = give_plan(profile, "INSURED_PLUS")
    Subscription.objects.filter(pk=subscription.pk).update(starts_at=timezone.now() - timedelta(days=120))
    return profile


def scam_journey(lookups, staff_set) -> dict:
    staff = staff_set["accounts"]
    kavita = insured_client("kavita", "Kavita", "Shah")
    sameer = make_person("sameer2", "Sameer", "Two", days_old=40)
    sameer_alt = make_person("sameer3", "Sameer", "Three", days_old=5)
    application = engagement(lookups, kavita, sameer, "Modular kitchen", 60000, 45000)
    conversation = open_direct_chat(application, kavita)[0]
    send_message(conversation, kavita, "Welcome aboard. When can you start?")
    warned = send_message(
        conversation, sameer, "Please send an advance for material to my UPI sameer.two@okaxis today."
    )
    record_sighting(sameer, "demo-device-77", "demo-ip-1")
    record_sighting(sameer_alt, "demo-device-77", "demo-ip-2")
    incident = timezone.localdate(timezone.now() - timedelta(hours=20))
    report = {
        "category": "ADVANCE_FEE_FRAUD",
        "incident_date": incident,
        "amount_involved": Decimal("40000"),
        "summary": SCAM_SUMMARY,
        "respondent": sameer,
        "application": application,
        "cybercell_ack_number": CYBERCELL_ACK,
    }
    scam = open_case(kavita, Case.Kind.SCAM, report)
    claim = claims.claim_from_dispute(
        scam,
        kavita,
        {
            "amount_involved": Decimal("40000"),
            "transaction_ref": "UPI-DEMO-552190",
            "payment_proof": proof_file("upi-receipt.pdf"),
            "cybercell_ack_number": CYBERCELL_ACK,
        },
    )
    investigator = staff["INVESTIGATOR"]
    add_linked_profiles(scam, [sameer_alt], investigator)
    flow.decide(
        scam,
        "FRAUD_CONFIRMED",
        "Advance taken, then contact cut; second account on the same device.",
        investigator,
    )
    result = assessment.assess_claim(
        claim,
        investigator,
        {"payment_verified": True},
        "CLAIM_APPROVED",
        "UPI reference matches the bank statement; fraud confirmed in the linked case.",
    )
    payouts.top_up_reserve(Decimal("500000"), staff["FINANCE"], "Demo guarantee reserve")
    assessment.approve_claim(claim, staff["CLAIMS_APPROVER"])
    assessment.approve_claim(claim, staff["SECOND_CLAIMS_APPROVER"])
    payout = payouts.set_beneficiary(claim, kavita, {"name": "Kavita Shah", "vpa": "kavita.shah@okaxis"})
    payouts.mark_paid(payout)
    referral = refer_to_cybercell(scam, investigator, staff_set["password"])
    return {
        "scam": scam,
        "claim": claim,
        "assessment": result,
        "payout": payout,
        "warned": warned,
        "referral": referral,
        "people": {"kavita": kavita, "sameer2": sameer, "sameer3": sameer_alt},
    }


def refer_to_cybercell(scam, investigator, password):
    agency, _ = CybercellAgency.objects.get_or_create(
        name="Gujarat State Cyber Crime Cell (demo)",
        defaults={"state": "Gujarat", "contact_email": "cybercell@demo.fmc.local"},
    )
    officer = make_person("cyber-officer", "Demo", "Officer", days_old=10, phone=False, plan=False).account
    cybercell.add_officer(officer, agency, timezone.now() + timedelta(days=180), investigator)
    officer.set_password(password)
    officer.save(update_fields=["password"])
    referral = cybercell.refer_case(scam, agency, investigator, complaint_number=CYBERCELL_ACK)
    referral.refresh_from_db()
    return referral


def dispute_journey(lookups, people, staff_set) -> Case:
    staff = staff_set["accounts"]
    neha = people["neha"]
    client = make_person("dinesh", "Dinesh", "Mehta", days_old=150)
    application = engagement(lookups, client, neha, "Showroom shelving", 80000, 76000)
    report = {
        "category": "NON_PAYMENT",
        "incident_date": timezone.localdate() - timedelta(days=3),
        "amount_involved": Decimal("53200"),
        "summary": DISPUTE_SUMMARY,
        "application": application,
    }
    case = open_case(neha, Case.Kind.DISPUTE, report)
    investigator = staff["INVESTIGATOR"]
    flow.request_response(case, investigator)
    Case.objects.filter(pk=case.pk).update(response_due_at=timezone.now() - timedelta(minutes=1))
    flow.watch_deadlines()
    case.refresh_from_db()
    add_statement(case, client.account, "Sorry, I was travelling. I will pay after checking the shelves.")
    return flow.decide(
        case, "FAVOUR_COMPLAINANT", "Work delivered as agreed; the final payment is owed.", investigator
    )


def rejected_claims(lookups) -> dict:
    pooja = insured_client("pooja", "Pooja", "Desai")
    imran = make_person("imran", "Imran", "Qureshi", days_old=90)
    late = engagement(lookups, pooja, imran, "Wardrobe polish", 30000, 25000)
    refusals = {}
    base = {
        "category": "NON_DELIVERY",
        "amount_involved": Decimal("20000"),
        "summary": SCAM_SUMMARY,
        "respondent": imran,
        "application": late,
        "transaction_ref": "UPI-DEMO-1",
    }
    try:
        claims.open_claim(
            pooja,
            {
                **base,
                "incident_date": timezone.localdate() - timedelta(days=45),
                "payment_proof": proof_file("late.pdf"),
            },
        )
    except RuleBroken as error:
        refusals["late"] = error.message
    record_sighting(pooja, "demo-device-shared", "demo-ip-9")
    record_sighting(imran, "demo-device-shared", "demo-ip-9")
    try:
        claims.open_claim(
            pooja,
            {
                **base,
                "incident_date": timezone.localdate() - timedelta(days=2),
                "payment_proof": proof_file("linked.pdf"),
            },
        )
    except RuleBroken as error:
        refusals["linked"] = error.message
    return {"refusals": refusals, "people": {"pooja": pooja, "imran": imran}}
