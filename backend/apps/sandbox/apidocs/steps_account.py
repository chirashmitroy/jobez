import hashlib
import hmac

from django.conf import settings

from apps.billing.pdf import render_document
from apps.billing.services.subscriptions import forget_plan_status
from apps.core.sms import last_dummy_sms
from apps.core.validators import gstin_check_character
from apps.sandbox.apidocs.context import NEW_USER_EMAIL
from apps.sandbox.demo.billing_journeys import capture
from apps.users.models import Profile

DEMO_GSTIN = "24AAACF1234A1Z" + gstin_check_character("24AAACF1234A1Z")
START = "1. Getting started (sign-in, consent, session)"
PROFILE = "2. My profile (phone, KYC, GSTIN, work areas, portfolio, skills)"
BILLING = "3. Plans and payments"
PRIVACY = "12. Privacy and my data"
SESSION = "13. Staying signed in and signing out"
NEW = "New user (Asha)"


def getting_started(rec, ctx):
    rec.call(
        START,
        "Health check",
        "Is the backend up? `beat` says whether scheduled jobs are running.",
        NEW,
        "GET",
        "/api/health/",
    )
    rec.call(
        START,
        "Sign in with Google",
        "PRODUCTION sign-in. Send the ID token Google gives your sign-in button. "
        "A bad or expired token answers like this; a good one answers exactly like the development sign-in "
        "below.",
        NEW,
        "POST",
        "/api/auth/google/",
        {"id_token": ".".join(["expired", "google", "jwt"])},
    )
    rec.call(
        START,
        "Get the CSRF cookie",
        "Call this once when the app loads. It sets the `csrftoken` cookie that "
        "every POST, PATCH, PUT and DELETE must echo back in the `X-CSRFToken` header.",
        NEW,
        "GET",
        "/api/auth/csrf/",
    )
    rec.call(
        START,
        "Privacy information (public)",
        "Shows the current privacy notice, grievance officer and data "
        "retention rules. No sign-in needed. Link to it from your footer.",
        NEW,
        "GET",
        "/api/privacy/info/",
    )
    rec.call(
        START,
        "List plans (public)",
        "Pricing page. No sign-in needed. Prices include GST.",
        NEW,
        "GET",
        "/api/billing/plans/",
    )
    rec.call(
        START,
        "Sign in (development shortcut)",
        "LOCAL DEVELOPMENT ONLY: signs in any existing demo email. In "
        'production use `POST /api/auth/google/` with `{"id_token": "<Google ID token>"}`; the response '
        "is the "
        "same. Look at `consent_required`: if true, show the privacy notice screen next.",
        NEW,
        "POST",
        "/api/auth/dev-login/",
        {"email": NEW_USER_EMAIL},
    )
    rec.call(
        START,
        "Any page before consent is refused",
        "Until the user accepts the privacy notice every endpoint "
        "except consent, logout and privacy info answers 403 with this message.",
        NEW,
        "GET",
        "/api/auth/me/",
    )
    version = rec.calls[-2].response["notice"]["version"]
    rec.call(
        START,
        "Accept the privacy notice",
        "Send the notice `version` you showed, `age_confirmed: true` (the "
        "18+ checkbox) and the purposes the user ticked. ACCOUNT and MARKETPLACE are required; LOCATION, "
        "VERIFICATION, ANALYTICS and MARKETING are optional. Sending `age_confirmed: false` deactivates "
        "the account.",
        NEW,
        "POST",
        "/api/auth/consent/",
        {
            "notice_version": version,
            "age_confirmed": True,
            "purposes": ["ACCOUNT", "MARKETPLACE", "LOCATION"],
        },
    )
    rec.call(
        START,
        "Who am I",
        "Load this after sign-in and on every app start. Besides the profile it tells you "
        "what is missing: phone verification, KYC, plan, consent.",
        NEW,
        "GET",
        "/api/auth/me/",
    )


def my_profile(rec, ctx):
    rec.call(
        PROFILE,
        "Edit my name, bio, company, work mode",
        "Only these fields can be edited here. work_mode is ONSITE, REMOTE or BOTH.",
        NEW,
        "PATCH",
        "/api/auth/me/",
        {
            "first_name": "Asha",
            "last_name": "Iyer",
            "bio": "Interior designer, 6 years.",
            "work_mode": "BOTH",
        },
    )
    rec.call(
        PROFILE,
        "Send a phone OTP",
        "Sends a 6-digit code by SMS. Indian mobile numbers only. Limited to 5 per hour.",
        NEW,
        "POST",
        "/api/me/phone/send-otp/",
        {"phone": "9876501234"},
    )
    otp = (last_dummy_sms("+919876501234") or "000000")[-6:]
    rec.call(
        PROFILE,
        "Wrong OTP",
        "What a wrong code looks like.",
        NEW,
        "POST",
        "/api/me/phone/verify/",
        {"phone": "9876501234", "otp": "000000" if otp != "000000" else "111111"},
    )
    rec.call(
        PROFILE,
        "Verify the phone OTP",
        "Send the code the user typed.",
        NEW,
        "POST",
        "/api/me/phone/verify/",
        {"phone": "9876501234", "otp": otp},
    )
    rec.call(
        PROFILE,
        "Start KYC",
        "Returns a `redirect_url`. Send the user there; the KYC partner sends them back to "
        "your `/kyc/return?code=...` page.",
        NEW,
        "POST",
        "/api/me/kyc/start/",
    )
    rec.call(
        PROFILE,
        "Finish KYC",
        "Post the `code` from the return URL. (In this demo the code `verified:<name>` means success.)",
        NEW,
        "POST",
        "/api/me/kyc/complete/",
        {"code": "verified:Asha Iyer"},
    )
    rec.call(
        PROFILE,
        "Verify a GSTIN (optional)",
        "For businesses that want GST invoices.",
        NEW,
        "POST",
        "/api/me/gstin/verify/",
        {"gstin": DEMO_GSTIN},
    )
    work_areas(rec, ctx)
    portfolio_and_skills(rec, ctx)


def work_areas(rec, ctx):
    rec.call(
        PROFILE,
        "Search localities",
        "Autocomplete for the work-area picker. `search` is optional.",
        NEW,
        "GET",
        "/api/localities/?search=nav",
    )
    area = rec.call(
        PROFILE,
        "Add a work area",
        "Where the user can work: either pick a `locality` id, or send "
        "`latitude` and `longitude`. `radius_km` is how far they travel (0.5 to 100).",
        NEW,
        "POST",
        "/api/me/work-areas/",
        {"label": "Home", "locality": ctx.locality.pk, "radius_km": "12"},
    )
    rec.call(PROFILE, "List my work areas", "", NEW, "GET", "/api/me/work-areas/")
    rec.call(
        PROFILE,
        "Change a work area",
        "Send only the fields you change.",
        NEW,
        "PATCH",
        f"/api/me/work-areas/{area['id']}/",
        {"radius_km": "15"},
    )


def portfolio_and_skills(rec, ctx):
    item = rec.call(
        PROFILE,
        "Add a portfolio item",
        "A link to past work.",
        NEW,
        "POST",
        "/api/me/portfolio/",
        {"title": "Cafe interior, Bopal", "url": "https://example.com/cafe", "description": "Full fit-out."},
    )
    rec.call(PROFILE, "List my portfolio", "", NEW, "GET", "/api/me/portfolio/")
    rec.call(
        PROFILE,
        "Delete a portfolio item",
        "Answers 204 with no body.",
        NEW,
        "DELETE",
        f"/api/me/portfolio/{item['id']}/",
    )
    rec.call(
        PROFILE,
        "Project types (lookup)",
        "For the project form and the `type` feed filter.",
        NEW,
        "GET",
        "/api/project-types/",
    )
    rec.call(
        PROFILE,
        "Industries (lookup)",
        "For the project form and the `industry` feed filter.",
        NEW,
        "GET",
        "/api/industries/",
    )
    rec.call(
        PROFILE,
        "All skills (lookup)",
        "Use for skill pickers and feed filters. Also `/api/project-types/` and "
        "`/api/industries/` work the same way.",
        NEW,
        "GET",
        "/api/skills/",
    )
    skill = rec.call(
        PROFILE,
        "Add a skill to my profile",
        "`level` is computed by the server: SELF (claimed), "
        "DOCUMENT, CONFIRMED (verified credential) or ASSESSED (passed a test).",
        NEW,
        "POST",
        "/api/me/skills/",
        {"skill": ctx.skills["Interior Design"].pk, "years_experience": "6"},
    )
    rec.call(PROFILE, "List my skills", "", NEW, "GET", "/api/me/skills/")
    rec.call(
        PROFILE,
        "Change years of experience",
        "",
        NEW,
        "PATCH",
        f"/api/me/skills/{skill['id']}/",
        {"years_experience": "7"},
    )


def plans_and_payments(rec, ctx):
    rec.call(
        BILLING,
        "Feed without a plan is refused",
        "Marketplace pages need an active plan. Show the pricing page when you get this 403.",
        NEW,
        "GET",
        "/api/projects/",
    )
    rec.call(
        BILLING,
        "Save billing details",
        "Needed once before the first checkout. `state_code` is the 2-digit "
        "GST state code (24 = Gujarat). `gstin` is optional.",
        NEW,
        "PUT",
        "/api/billing/profile/",
        {
            "legal_name": "Asha Iyer",
            "address_line": "4 Law Garden",
            "city": "Ahmedabad",
            "state_code": "24",
            "pincode": "380006",
            "gstin": "",
        },
    )
    rec.call(
        BILLING,
        "Check a coupon",
        "Preview the discount before checkout.",
        NEW,
        "POST",
        "/api/billing/coupons/check/",
        {"code": "DEMO20", "plan_id": ctx.standard_monthly.pk},
    )
    started = rec.call(
        BILLING,
        "Start a checkout",
        "Creates a payment order. With the real (sandbox) gateway the "
        "response also has `checkout_url` and `key_id`: open `checkout_url` (or Razorpay Checkout with "
        "`key_id` and `order_id`). The plan becomes ACTIVE when the payment webhook arrives, usually "
        "within seconds; poll `GET /api/billing/subscriptions/`.",
        NEW,
        "POST",
        "/api/billing/subscriptions/",
        {"plan_id": ctx.standard_monthly.pk, "coupon_code": "DEMO20"},
    )
    pay_in_background(started)
    rec.call(
        BILLING,
        "After paying: confirm the checkout (optional)",
        "After the checkout page sends the user back "
        "with `razorpay_order_id`, `razorpay_payment_id` and `razorpay_signature`, post them here to show a "
        "'processing' state. The webhook is what really activates the plan.",
        NEW,
        "POST",
        "/api/billing/checkout/verify/",
        signed_checkout(started["checkout"]["order_id"]),
    )
    billing_history(rec, ctx)


def pay_in_background(started):
    order_id = started["checkout"]["order_id"]
    capture(order_id, f"docs_{order_id}", f"pay_docs_{order_id}")
    forget_plan_status(Profile.objects.get(account__email=NEW_USER_EMAIL).pk)


def signed_checkout(order_id: str) -> dict:
    payment_id = f"pay_docs_{order_id}"
    message = f"{order_id}|{payment_id}".encode()
    signature = hmac.new(settings.SANDBOX_KEY_SECRET.encode(), message, hashlib.sha256).hexdigest()
    return {"razorpay_order_id": order_id, "razorpay_payment_id": payment_id, "razorpay_signature": signature}


def billing_history(rec, ctx):
    subscriptions = rec.call(
        BILLING,
        "My subscriptions",
        "Shows status ACTIVE / PENDING / CANCELLED and dates.",
        NEW,
        "GET",
        "/api/billing/subscriptions/",
    )
    rec.call(
        BILLING,
        "My one-time purchases",
        "Paid verifications and assessments.",
        NEW,
        "GET",
        "/api/billing/purchases/",
    )
    invoices = rec.call(
        BILLING, "My tax invoices", "Every payment gets a GST invoice.", NEW, "GET", "/api/billing/invoices/"
    )
    first_invoice = (invoices or [{}])[0] if isinstance(invoices, list) else None
    if first_invoice and first_invoice.get("id"):
        render_document("invoice", first_invoice["id"])
        rec.call(
            BILLING,
            "Download an invoice PDF",
            "Open in a new tab or use an <a href> link; the browser sends the "
            "cookie. The PDF is generated a few seconds after payment; until then you get 404.",
            NEW,
            "GET",
            f"/api/billing/invoices/{first_invoice['id']}/pdf/",
        )
    rec.call(
        BILLING,
        "My credit notes",
        "Issued for refunds and upgrade credit.",
        NEW,
        "GET",
        "/api/billing/credit-notes/",
    )
    payment_id = (
        Profile.objects.get(account__email=NEW_USER_EMAIL).payments.values_list("pk", flat=True).first()
    )
    rec.call(
        BILLING,
        "Ask for a cooling-off refund",
        "Full refund within the cooling-off window if the plan was not used yet.",
        NEW,
        "POST",
        "/api/billing/refunds/",
        {"payment_id": payment_id},
    )
    rec.call(BILLING, "My refunds", "", NEW, "GET", "/api/billing/refunds/")
    if isinstance(subscriptions, list) and subscriptions:
        rec.call(
            BILLING,
            "Cancel auto-renew",
            "The plan keeps working until `ends_at`; it just will not renew.",
            NEW,
            "POST",
            f"/api/billing/subscriptions/{subscriptions[0]['id']}/cancel/",
        )


def privacy(rec, ctx):
    rec.call(PRIVACY, "My consents", "Current choice per purpose.", NEW, "GET", "/api/me/consents/")
    rec.call(
        PRIVACY,
        "Change optional consents",
        "Turning LOCATION off deletes the user's work areas. ACCOUNT and "
        "MARKETPLACE cannot be turned off (that means deleting the account).",
        NEW,
        "PATCH",
        "/api/me/consents/",
        {"consents": {"MARKETING": True, "LOCATION": True}},
    )
    rec.call(
        PRIVACY,
        "Save a nominee",
        "Who may act for the user in case of death or incapacity.",
        NEW,
        "PUT",
        "/api/me/nominee/",
        {"name": "Ravi Iyer", "relation": "Brother", "contact": "ravi@example.com"},
    )
    rec.call(PRIVACY, "My nominee", "", NEW, "GET", "/api/me/nominee/")
    export = rec.call(
        PRIVACY,
        "Download all my data (request)",
        "Builds a ZIP in the background (status RECEIVED, "
        "then COMPLETED with `download_ready: true`). Once per 30 days.",
        NEW,
        "POST",
        "/api/privacy/requests/",
        {"kind": "ACCESS"},
    )
    rec.call(
        PRIVACY,
        "Download the export",
        "Needs a Google sign-in within the last 10 minutes. Until the ZIP is ready you get this message.",
        NEW,
        "GET",
        f"/api/privacy/requests/{export['id']}/download/",
    )
    rec.call(
        PRIVACY,
        "Send a grievance",
        "Free text to the grievance officer. Also kind CORRECTION.",
        NEW,
        "POST",
        "/api/privacy/requests/",
        {"kind": "GRIEVANCE", "details": "I was charged twice for one plan."},
    )
    rec.call(PRIVACY, "My privacy requests", "", NEW, "GET", "/api/privacy/requests/")
    delete_account(rec, ctx)


def delete_account(rec, ctx):
    erasure = rec.call(
        PRIVACY,
        "Delete my account",
        "Needs a fresh Google sign-in (last 10 minutes). The account is "
        "switched off at once and erased after 30 days. The response clears the sign-in cookies; send "
        "the user to a goodbye page.",
        NEW,
        "POST",
        "/api/privacy/requests/",
        {"kind": "ERASURE", "details": "Please delete my account."},
    )
    rec.call(
        PRIVACY,
        "Signing in again during the 30 days",
        "The user can sign in again; `erasure_pending` is true and "
        "every page except cancel is refused. Show a 'Cancel deletion' button.",
        NEW,
        "POST",
        "/api/auth/dev-login/",
        {"email": NEW_USER_EMAIL},
    )
    rec.call(PRIVACY, "Other pages while deletion is pending", "", NEW, "GET", "/api/auth/me/")
    rec.call(
        PRIVACY,
        "Cancel the deletion",
        "Everything works again after this.",
        NEW,
        "POST",
        f"/api/privacy/requests/{erasure['id']}/cancel/",
    )


def session(rec, ctx):
    rec.call(
        SESSION,
        "Refresh the session",
        "The access cookie lasts a few minutes. When any call answers 401, call "
        "this once and retry the original call. If refresh also answers 401, send the user to sign in.",
        NEW,
        "POST",
        "/api/auth/refresh/",
    )
    rec.call(SESSION, "Sign out", "Clears both cookies.", NEW, "POST", "/api/auth/logout/")
    rec.call(SESSION, "After signing out", "Every protected call answers 401.", NEW, "GET", "/api/auth/me/")
