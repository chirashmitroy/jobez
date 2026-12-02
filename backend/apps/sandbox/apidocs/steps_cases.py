from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.sandbox.apidocs.recorder import sample_pdf
from apps.sandbox.demo.people import demo_email
from apps.users.models import Profile

VERIFY = "10. Verification (credentials, DigiLocker, skill tests)"
TRUST = "11. Safety (reports, strikes, appeals)"
CASES = "14. Disputes, scam reports and protection claims"
NEW = "New user (Asha)"
WORKER = "Worker (Varun)"
CLIENT = "Client (Omkar)"
KAVITA = "Insured client (Kavita)"
DINESH = "Client in a dispute (Dinesh)"
ROHAN = "Worker with a strike (Rohan)"


def verification(rec, ctx):
    credential = rec.call(
        VERIFY,
        "Add a credential",
        "multipart/form-data. `kind` is DEGREE, CERTIFICATE or PROJECT. "
        "`document` (pdf/jpg/png/webp, max 10 MB) and `skill_ids` are optional. With a document the "
        "level becomes DOCUMENT.",
        NEW,
        "POST",
        "/api/credentials/",
        {
            "kind": "CERTIFICATE",
            "title": "Diploma in Interior Design",
            "issuer": "CEPT University",
            "year": "2018",
            "document": sample_pdf("diploma.pdf"),
        },
        multipart=True,
    )
    rec.call(
        VERIFY,
        "My credentials",
        "`open_case_status` shows a running verification.",
        NEW,
        "GET",
        "/api/credentials/",
    )
    rec.call(
        VERIFY,
        "Edit a credential",
        "Verified credentials cannot be edited.",
        NEW,
        "PATCH",
        f"/api/credentials/{credential['id']}/",
        {"title": "PG Diploma in Interior Design"},
    )
    rec.call(
        VERIFY,
        "Download my document",
        "Like chat files, documents are virus-scanned before download.",
        NEW,
        "GET",
        f"/api/credentials/{credential['id']}/document/",
    )
    rec.call(
        VERIFY,
        "Ask the team to verify it",
        "Uses the Insured+ quota if any, otherwise returns a `checkout` to "
        "pay for the check (same flow as plans).",
        NEW,
        "POST",
        f"/api/credentials/{credential['id']}/verify/",
    )
    rec.call(
        VERIFY,
        "DigiLocker: start",
        "Free, instant verification of government-issued documents. Send the user "
        "to `redirect_url`; DigiLocker sends them back to your page with `?code=...`.",
        NEW,
        "POST",
        "/api/verification/digilocker/start/",
    )
    fetched = rec.call(
        VERIFY,
        "DigiLocker: read the documents",
        "Post the `code`. Returns a short-lived `token` and the documents found. Show them as a checklist.",
        NEW,
        "POST",
        "/api/verification/digilocker/callback/",
        {"code": "demo-code:Asha Iyer"},
    )
    rec.call(
        VERIFY,
        "DigiLocker: import the chosen documents",
        "Imported documents become CONFIRMED credentials if the name matches the KYC name.",
        NEW,
        "POST",
        "/api/verification/digilocker/import/",
        {"token": fetched["token"], "doc_ids": [doc["doc_id"] for doc in fetched["documents"]]},
    )
    rec.call(
        VERIFY,
        "Take a skill test",
        "Returns the test in `assessment` (open `test_url` when it is set) and a `checkout` if the test must "
        "be paid. Passing marks the skill ASSESSED for a year.",
        NEW,
        "POST",
        "/api/assessments/",
        {"skill_id": ctx.skills["Interior Design"].pk},
    )
    rec.call(VERIFY, "My skill tests", "", NEW, "GET", "/api/assessments/")


def safety(rec, ctx):
    rec.call(
        TRUST,
        "Report someone",
        "`content_type` is PROFILE, PROJECT, APPLICATION or MESSAGE and `object_id` the "
        "id of that item. `reason` is SCAM, SPAM, FAKE_PROFILE, ABUSE or OTHER.",
        WORKER,
        "POST",
        "/api/reports/",
        {
            "target_profile_id": Profile.objects.get(account__email=demo_email("sameer")).pk,
            "content_type": "PROFILE",
            "reason": "SCAM",
            "details": "Asked for a registration fee on WhatsApp.",
        },
    )
    strikes = rec.call(
        TRUST,
        "My strikes",
        "Warnings and restrictions on the account, with appeal status.",
        ROHAN,
        "GET",
        "/api/me/strikes/",
    )
    if isinstance(strikes, list) and strikes:
        rec.call(
            TRUST,
            "Appeal a strike",
            "Once per strike, within 14 days. This demo strike is older, so you see the refusal message.",
            ROHAN,
            "POST",
            f"/api/strikes/{strikes[0]['id']}/appeal/",
            {"text": "The client cancelled; I was not a no-show. I have the chat to prove it."},
        )


def cases(rec, ctx, application):
    rec.call(
        CASES, "My cases", "Cases I opened, and disputes opened against me.", KAVITA, "GET", "/api/cases/"
    )
    rec.call(
        CASES,
        "Case details",
        "Status, decision, statements, my evidence and the timeline events I may see.",
        KAVITA,
        "GET",
        f"/api/cases/{ctx.kavita_claim.pk}/",
    )
    rec.call(
        CASES,
        "Claim payout and bank details",
        "After a claim is approved the claimant adds a UPI id or bank "
        "account here (`GET` shows payout status).",
        KAVITA,
        "GET",
        f"/api/cases/{ctx.kavita_claim.pk}/claim/beneficiary/",
    )
    dispute = rec.call(
        CASES,
        "Open a dispute",
        "Only about an ACCEPTED application, within 30 days of finishing. "
        "`kind` DISPUTE needs `application_id`; `kind` SCAM needs `respondent_id`. Summary at least 100 "
        "characters. Categories: NON_PAYMENT, NON_DELIVERY, QUALITY, SCOPE, CONDUCT, ADVANCE_FEE_FRAUD, "
        "IMPERSONATION, FAKE_PROJECT, PHISHING, OTHER.",
        WORKER,
        "POST",
        "/api/cases/",
        {
            "kind": "DISPUTE",
            "category": "NON_PAYMENT",
            "application_id": application["id"],
            "incident_date": str(timezone.localdate()),
            "amount_involved": "50000.00",
            "summary": "The desk was delivered and installed on time. The client has paid only the advance "
            "and is not answering about the remaining 50,000 rupees.",
        },
    )
    rec.call(
        CASES,
        "Add a statement",
        "Text for the investigator. The other party sees statements in disputes.",
        WORKER,
        "POST",
        f"/api/cases/{dispute['id']}/statements/",
        {"body": "Photos of the installed desk attached."},
    )
    evidence = rec.call(
        CASES,
        "Add evidence",
        "multipart/form-data: `kind` FILE, LINK, TEXT or PAYMENT_PROOF, plus `file`, "
        "`link` or `text`. PAYMENT_PROOF also needs `transaction_ref` (UPI or bank reference). Max 30 items.",
        WORKER,
        "POST",
        f"/api/cases/{dispute['id']}/evidence/",
        {"kind": "PAYMENT_PROOF", "transaction_ref": "UPI-77881234", "file": sample_pdf("advance.pdf")},
        multipart=True,
    )
    rec.call(
        CASES,
        "Download evidence",
        "Like every upload, evidence is virus-scanned first; right after upload "
        "you get this message, a few seconds later the file.",
        WORKER,
        "GET",
        f"/api/cases/{dispute['id']}/evidence/{evidence['id']}/file/",
    )
    rec.call(
        CASES,
        "Withdraw my case",
        "Only the person who opened it, before a decision.",
        WORKER,
        "POST",
        f"/api/cases/{dispute['id']}/withdraw/",
    )
    rec.call(
        CASES,
        "Appeal a decision",
        "Once, within 7 days of the decision, by either party in a dispute.",
        DINESH,
        "POST",
        f"/api/cases/{ctx.dispute.pk}/appeal/",
        {"text": "I paid part of the amount in cash."},
    )
    claims(rec, ctx)


def claims(rec, ctx):
    rec.call(
        CASES,
        "File a protection claim",
        "Insured and Insured+ members only. multipart/form-data with the "
        "payment proof. For fraud above ₹10,000 a cyber crime acknowledgement number (from "
        "cybercrime.gov.in or "
        "1930) is required. Every rule failure answers 400 with a plain message, like this one.",
        KAVITA,
        "POST",
        "/api/claims/",
        {
            "category": "ADVANCE_FEE_FRAUD",
            "incident_date": str(timezone.localdate() - timedelta(days=45)),
            "amount_involved": str(Decimal("15000")),
            "summary": "Paid an advance, no work done.",
            "application_id": "",
            "respondent_id": ctx.varun.pk,
            "transaction_ref": "UPI-1",
            "payment_proof": sample_pdf("upi.pdf"),
        },
        multipart=True,
    )
    rec.call(
        CASES,
        "Turn a scam report into a claim",
        "From your own SCAM or DISPUTE case: copies the details and "
        "adds the payment proof. Refused here because this case already has a claim.",
        KAVITA,
        "POST",
        f"/api/cases/{ctx.kavita_scam.pk}/claim/",
        {"amount_involved": "40000", "transaction_ref": "UPI-2", "payment_proof": sample_pdf("upi2.pdf")},
        multipart=True,
    )
