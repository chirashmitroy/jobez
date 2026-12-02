# Find My Co-worker: frontend API guide

This guide is for the person building the website or app. It assumes you have never connected a frontend to a backend before. Read it top to bottom once (about 30 minutes), then keep [api/ENDPOINTS.md](api/ENDPOINTS.md) open while you build screens.

## What you get

| File | What it is | When to use it |
|---|---|---|
| `docs/API_GUIDE.md` (this file) | How everything fits together, with code | Read first |
| [`docs/api/api-client.js`](api/api-client.js) | A ready-made JavaScript helper | Copy it into your project as `src/api.js` |
| [`docs/api/ENDPOINTS.md`](api/ENDPOINTS.md) | Every endpoint with a **real** request and response | Look up an endpoint while building a screen |
| [`docs/api/FindMyCoworker.postman_collection.json`](api/FindMyCoworker.postman_collection.json) | Postman collection (125 ready requests) | Try calls by clicking "Send" before writing code |
| [`docs/api/openapi.yaml`](api/openapi.yaml) | OpenAPI 3 description | Open it at https://editor.swagger.io for a clickable API browser, or generate a typed client |
| [`docs/SAMPLE_DATA.md`](SAMPLE_DATA.md) | The demo people and projects | To know which demo account shows what |

Every example in these files was produced by calling the real backend, so the field names and shapes are exactly what you will receive.

---

## 1. Start the backend on your machine

Ask the backend owner, or follow the [README](../README.md). In short:

```bash
cd job-Ez
cp .env.example .env
docker compose up -d
docker compose exec web python manage.py seed_demo --with-cases
```

The API now runs at **http://localhost:8000**. Check it in the browser: http://localhost:8000/api/health/ should show `{"status": "ok", ...}`.

---

## 2. Six ideas you need before the first line of code

### 2.1 An API call is a URL plus a method

`GET /api/projects/` means "read the list of projects". `POST /api/projects/` means "create a project". The four methods you will use:

| Method | Meaning | Has a body? |
|---|---|---|
| `GET` | read | no |
| `POST` | create, or do an action ("apply", "cancel") | usually |
| `PATCH` | change some fields | yes (only the fields you change) |
| `PUT` | replace a whole thing (billing details, nominee) | yes |
| `DELETE` | remove | no |

Every path starts with `/api/` and **ends with a slash** (`/api/auth/me/`, not `/api/auth/me`). A missing slash gives 404.

### 2.2 Data goes both ways as JSON

You send `{"cover_note": "Hi", "quoted_amount": "90000"}` and receive JSON back. Money is always a **string** with two decimals (`"250000.00"`) so it never loses paise. Dates are ISO strings: `"2026-11-18"` for a date, `"2026-10-04T20:48:21+05:30"` for a moment. Ids are numbers.

### 2.3 You never touch tokens: the browser keeps cookies

When the user signs in, the backend sets two cookies the browser stores and sends automatically: `access` (15 minutes) and `refresh` (7 days). They are **HttpOnly**, which means your JavaScript cannot read them. That is on purpose: a malicious script cannot steal them. You only need to:

- send every request with `credentials: "include"` (the helper does it), and
- call `POST /api/auth/refresh/` when a request answers **401**, then retry (the helper does it).

### 2.4 CSRF: one extra header on every change

Because sign-in lives in cookies, the backend must make sure a request really comes from your app and not from another website. So every `POST`, `PATCH`, `PUT` and `DELETE` must carry the header `X-CSRFToken` with the value of the `csrftoken` cookie. Call `GET /api/auth/csrf/` once when the app loads to get that cookie. The helper does all of this. If you forget, you get **403 "CSRF Failed"**.

### 2.5 The status code tells you what happened

| Code | Meaning | What your app should do |
|---|---|---|
| 200 / 201 | worked (201 = something was created) | use the JSON |
| 204 | worked, nothing to return | nothing |
| 400 | the request breaks a rule or a field is wrong | show the message (see section 7) |
| 401 | not signed in, or the session expired | the helper refreshes once; if still 401, go to the sign-in page |
| 403 | signed in but not allowed: no plan, consent missing, not your project | show the message; for "An active plan is required." open the pricing page |
| 404 | does not exist, or it is not yours | show "Not found" |
| 429 | too many attempts | show "Please wait a minute" |

### 2.6 Every error has a readable message

Errors come in one of two shapes:

```json
{"detail": "You already applied to this project."}
```

```json
{"title": ["This field may not be blank."], "payment_amount": ["Ensure this value is greater than or equal to 1."]}
```

The first is a message for the whole action: show it in a toast or banner. The second maps form field names to messages: show each one under its input. `non_field_errors` is a message for the whole form.

---

## 3. Connect your frontend (do this once)

### 3.1 Use a dev proxy (strongly recommended)

Your frontend runs on `http://localhost:3000` (or 5173 for Vite), the API on `http://localhost:8000`. The simplest setup is to let your dev server forward `/api` and `/ws` to the backend, so the browser thinks everything is one site and cookies "just work".

**Vite** (`vite.config.js`):

```js
export default {
  server: {
    port: 3000,
    proxy: {
      "/api": "http://localhost:8000",
      "/ws": { target: "ws://localhost:8000", ws: true },
    },
  },
};
```

**Next.js** (`next.config.js`):

```js
module.exports = {
  async rewrites() {
    return [{ source: "/api/:path*", destination: "http://localhost:8000/api/:path*" }];
  },
};
```

With a proxy, keep `API_BASE = ""` in `api.js`. For WebSockets in Next.js, connect directly to `ws://localhost:8000/ws/` (set `API_BASE` only for `connectLive`, or open the socket URL yourself).

Without a proxy, set `API_BASE = "http://localhost:8000"` in `api.js`, and always open your app as `http://localhost:3000` (**not** `127.0.0.1`), because cookies are shared by host name. The backend already allows `http://localhost:3000` (setting `FRONTEND_ORIGIN`). If your app runs on another port, ask the backend owner to change `FRONTEND_ORIGIN` in `.env`.

### 3.2 Copy the helper

Copy [`docs/api/api-client.js`](api/api-client.js) to `src/api.js`. It exports:

```js
import { api, upload, downloadUrl, connectLive, ApiError } from "./api";

const me = await api("/api/auth/me/");                                   // GET
const created = await api("/api/projects/", { method: "POST", body: {...} }); // JSON body
await api(`/api/me/work-areas/${id}/`, { method: "PATCH", body: { radius_km: "15" } });
await api(`/api/me/portfolio/${id}/`, { method: "DELETE" });
await upload(`/api/conversations/${id}/messages/`, { body: "Sketch", attachment: file }); // files
<a href={downloadUrl(`/api/billing/invoices/${id}/pdf/`)}>Invoice</a>            // downloads
```

Errors are thrown as `ApiError` with `error.status`, `error.message` (ready to show) and `error.fieldErrors` (per field):

```js
try {
  await api(`/api/projects/${projectId}/apply/`, { method: "POST", body: form });
  showToast("Application sent");
} catch (error) {
  if (error.status === 403 && error.message === "An active plan is required.") return navigate("/pricing");
  setFieldErrors(error.fieldErrors); // { cover_note: ["This field is required."] }
  showToast(error.message);
}
```

---

## 4. Signing in and the first screens

### 4.1 Google sign-in (production)

Use Google Identity Services on your sign-in page. When Google gives you a credential (an "ID token"), send it to the backend:

```html
<script src="https://accounts.google.com/gsi/client" async></script>
<div id="g_id_onload" data-client_id="YOUR_GOOGLE_CLIENT_ID" data-callback="onGoogleSignIn"></div>
<div class="g_id_signin"></div>
```

```js
window.onGoogleSignIn = async ({ credential }) => {
  const session = await api("/api/auth/google/", { method: "POST", body: { id_token: credential } });
  routeAfterSignIn(session);
};
```

The Google client id comes from the backend owner (`GOOGLE_CLIENT_ID`).

### 4.2 Development sign-in (no Google needed)

On your local machine you can sign in as any demo user:

```js
const session = await api("/api/auth/dev-login/", { method: "POST", body: { email: "omkar@demo.fmc.local" } });
```

Useful demo users (all listed in [SAMPLE_DATA.md](SAMPLE_DATA.md)):

| Email | Who | Good for testing |
|---|---|---|
| `omkar@demo.fmc.local` | Client who owns the showcase projects | Posting projects, **ranked applicants** |
| `varun@demo.fmc.local` | Top-ranked carpenter | Feed, applying, public profile |
| `neha@demo.fmc.local` | Worker with a won dispute | Cases |
| `riya@demo.fmc.local` | Newcomer shown as "rising talent" | Rising badge |
| `kavita@demo.fmc.local` | Insured+ client who was scammed and got paid | Claims and payouts |
| `rekha@demo.fmc.local` | Remote developer | Remote projects |

### 4.3 What the sign-in answer tells you

`POST /api/auth/google/`, `POST /api/auth/dev-login/` and `GET /api/auth/me/` all return the same shape:

```json
{
  "profile": { "id": 40428, "email": "asha@example.com", "first_name": "", "last_name": "", "work_mode": "BOTH",
               "phone": "", "kyc_status": "NONE", "gstin": "", "standing": "NORMAL", ... },
  "phone_verified": false,
  "kyc_status": "NONE",
  "has_active_plan": false,
  "consent_required": true,
  "notice": { "version": "2026-01", "url": "http://localhost:3000/privacy", "summary": "..." },
  "erasure_pending": false
}
```

Decide the next screen from these flags, in this order:

```js
function routeAfterSignIn(session) {
  if (session.erasure_pending) return navigate("/account/deletion-pending"); // offer "Cancel deletion"
  if (session.consent_required) return navigate("/consent");                  // show session.notice
  if (!session.profile.first_name) return navigate("/onboarding/profile");
  if (!session.phone_verified) return navigate("/onboarding/phone");
  if (!session.has_active_plan) return navigate("/pricing");
  return navigate("/feed");
}
```

### 4.4 The consent screen (required by Indian data-protection law)

Show the notice summary with a link to `notice.url`, an "I am 18 or older" checkbox, and checkboxes for the purposes:

| Purpose | Required | Explain to the user as |
|---|---|---|
| `ACCOUNT` | yes | Sign-in, profile, security, billing |
| `MARKETPLACE` | yes | Showing your profile to clients, ranking, chat |
| `LOCATION` | no | Work areas and "near me" |
| `VERIFICATION` | no | KYC, DigiLocker, verification, skill tests |
| `ANALYTICS` | no | Product analytics |
| `MARKETING` | no | Announcements |

```js
await api("/api/auth/consent/", {
  method: "POST",
  body: { notice_version: session.notice.version, age_confirmed: true, purposes: ["ACCOUNT", "MARKETPLACE", "LOCATION"] },
});
```

Until consent is given, every other call answers **403 "Accept the privacy notice to continue."**. If the user unticks "18 or older", the backend refuses and switches the account off; show a polite "This service is for adults only" page.

### 4.5 When the app starts

```js
await api("/api/auth/csrf/");                // sets the CSRF cookie
try {
  routeAfterSignIn(await api("/api/auth/me/"));
} catch (error) {
  if (error.status === 401) navigate("/sign-in");
  else if (error.status === 403) navigate("/consent");  // consent missing or deletion pending
}
```

Sign out: `await api("/api/auth/logout/", { method: "POST" })`, then go to the sign-in page.

---

## 5. Screens and the endpoints behind them

Full details for each call are in [api/ENDPOINTS.md](api/ENDPOINTS.md). Use this table to plan screens.

### Onboarding

| Screen | Calls |
|---|---|
| Profile basics | `PATCH /api/auth/me/` with `first_name`, `last_name`, `bio`, `company_name`, `work_mode` (`ONSITE`, `REMOTE`, `BOTH`) |
| Phone | `POST /api/me/phone/send-otp/` `{phone}` → `POST /api/me/phone/verify/` `{phone, otp}` |
| Identity (KYC) | `POST /api/me/kyc/start/` → open `redirect_url` → your `/kyc/return?code=...` page calls `POST /api/me/kyc/complete/` `{code}` |
| Where I work | `GET /api/localities/?search=nav` (autocomplete) → `POST /api/me/work-areas/` |
| Skills | `GET /api/skills/` → `POST /api/me/skills/` `{skill, years_experience}` |
| Portfolio | `POST /api/me/portfolio/` `{title, url, description}` |

### Pricing and payment

| Screen | Calls |
|---|---|
| Pricing | `GET /api/billing/plans/` (works signed-out) |
| Billing details (once) | `PUT /api/billing/profile/` |
| Coupon box | `POST /api/billing/coupons/check/` `{code, plan_id}` |
| Pay | see section 9 |
| My plan, invoices, refunds | `GET /api/billing/subscriptions/`, `/invoices/`, `/credit-notes/`, `/refunds/`; PDF via `downloadUrl(".../pdf/")` |

### Worker side

| Screen | Calls |
|---|---|
| Feed | `GET /api/projects/` with filters (`search`, `skills=1,2`, `type`, `industry`, `work_mode`, `min_payment`, `max_payment`, `ordering`, `near=lat,lng`, `radius_km`, `page`) |
| Recommended tab | `GET /api/projects/?recommended=true` |
| Project page | `GET /api/projects/{id}/` |
| Apply | `POST /api/projects/{id}/apply/` `{cover_note, quoted_amount, timeline_days}` |
| Not interested | `POST /api/projects/{id}/pass/` |
| My applications | `GET /api/applications/` |
| Saved searches | `GET/POST /api/saved-searches/`, `PATCH/DELETE /api/saved-searches/{id}/` |
| Credentials & verification | `GET/POST /api/credentials/` (upload), `POST /api/credentials/{id}/verify/`, DigiLocker (`/api/verification/digilocker/start/` → `callback/` → `import/`), skill tests `GET/POST /api/assessments/` |

### Client side

| Screen | Calls |
|---|---|
| Post a project | `GET /api/project-types/`, `GET /api/industries/`, `GET /api/skills/` → `POST /api/projects/` |
| My projects | `GET /api/projects/mine/` |
| Edit / delete | `PATCH /api/projects/{id}/`, `DELETE /api/projects/{id}/` |
| **Ranked applicants** | `GET /api/projects/{id}/applicants/` (tabs: default, `?tab=not_eligible`, `?tab=scoring`, `?status=SHORTLISTED`) — see section 8 |
| Why this rank? | `GET /api/projects/{id}/applicants/{application_id}/score/` |
| Shortlist / hire / reject | `PATCH /api/applications/{id}/` `{status}` with `SHORTLISTED`, `ACCEPTED` or `REJECTED` |
| Finish project | `POST /api/projects/{id}/complete/` `{outcomes: [{application_id, outcome, delivered_on_time}]}` |
| Review | `POST /api/projects/{id}/reviews/` `{reviewee_id, rating, comment}` |
| Worker's public profile | `GET /api/profiles/{id}/` and `GET /api/profiles/{id}/reviews/` |

### Shared

| Screen | Calls |
|---|---|
| Chat list | `GET /api/conversations/` |
| Chat | `POST /api/applications/{id}/chat/` (open) → `GET/POST /api/conversations/{id}/messages/` → `POST /api/conversations/{id}/read/` |
| Notifications bell | `GET /api/notifications/`, `POST /api/notifications/read/`, live via WebSocket |
| Notification settings | `GET/PATCH /api/me/notification-preferences/` |
| Report someone | `POST /api/reports/` |
| My warnings | `GET /api/me/strikes/`, `POST /api/strikes/{id}/appeal/` |
| Disputes and claims | `GET/POST /api/cases/`, `GET /api/cases/{id}/`, statements, evidence, appeal, withdraw, `POST /api/claims/` |
| Privacy centre | `GET /api/privacy/info/`, `GET/PATCH /api/me/consents/`, `GET/PUT /api/me/nominee/`, `GET/POST /api/privacy/requests/` |

---

## 6. Lists and paging

There are three list shapes. Check the example in ENDPOINTS.md for each endpoint.

**Numbered pages** (feed, my projects, conversations, applicants): 20 items per page.

```json
{ "count": 139, "next": "http://localhost:8000/api/projects/?page=2", "previous": null, "results": [ ... ] }
```

Show `count` as the total, and load the next page with `?page=2` (keep your filters). `next` is `null` on the last page.

**Cursor pages** (chat messages, notifications): newest first. There is no page number; to load older items, call the URL in `next` exactly as given (strip the host if you use a proxy: `new URL(next).pathname + new URL(next).search`).

```json
{ "next": "http://localhost:8000/api/notifications/?cursor=cD0yMDI2...", "previous": null, "results": [ ... ] }
```

**Plain arrays** (skills, my work areas, invoices, subscriptions, credentials): everything at once, `[ {...}, {...} ]`.

---

## 7. Forms and validation

Send exactly the field names shown in ENDPOINTS.md. Show the server's messages; do not invent your own rules, the server is the source of truth. A useful pattern:

```js
const [errors, setErrors] = useState({});
async function submit(values) {
  try {
    await api("/api/projects/", { method: "POST", body: values });
  } catch (error) {
    setErrors(error.fieldErrors);          // { title: ["This field may not be blank."] }
    if (!Object.keys(error.fieldErrors).length) showToast(error.message); // { detail: "..." }
  }
}
// under each input: {errors.title && <p className="error">{errors.title.join(" ")}</p>}
```

Rules worth knowing in the UI:

- Money fields are strings: send `"90000"` or `"90000.00"`.
- Dates are `"YYYY-MM-DD"`.
- Phone numbers are Indian mobiles: `"9876501234"`, `"+919876501234"` and `"09876501234"` all work; the backend stores `+91…`.
- Case summaries need at least 100 characters: show a counter.
- On-site and hybrid projects need `latitude` and `longitude` (use a map picker).

---

## 8. The ranked applicants screen (the heart of the product)

`GET /api/projects/{id}/applicants/` returns the project owner's applicants, best match first:

```json
{
  "tab": "ranked",
  "page": 1,
  "results": [
    {
      "application_id": 41691,
      "applicant": { "id": 40201, "name": "Varun Patel", "avatar_url": "", "work_mode": "BOTH" },
      "proposal": { "cover_note": "...", "quoted_amount": "237500.00", "timeline_days": 30 },
      "status": "PENDING",
      "final_score": 85.08,
      "reasons": ["3/3 required skills", "3 verified skills", "4.0 km away"],
      "is_rising": false,
      "distance_km": 3.99,
      "eligible": true,
      "ineligible_reason": "",
      "scoring": false,
      "conversation_id": null
    }
  ]
}
```

How to show it:

- One card per applicant in the order given. **Do not sort it yourself.**
- Show `final_score` as a match percentage ("85% match"), and each entry of `reasons` as a small chip. Some reasons are warnings ("Quote far below budget", "Currently busy"): style chips that contain "below", "busy", "far" or "penalty" in amber.
- If `is_rising` is true, show a "Rising talent" badge: this is a promising newcomer the system deliberately gives a fair chance on page 1.
- Buttons: "Chat" (`POST /api/applications/{application_id}/chat/`, or open `conversation_id` if it is not null), "Shortlist", "Hire", "Reject" (`PATCH /api/applications/{application_id}/`).
- A "Why?" link opens `GET .../applicants/{application_id}/score/`: show the six parts (fit, reputation, proximity, verification, proposal, responsiveness) as bars from 0 to 1, plus `bonus`, `penalty` and `dampener` in points.
- Tabs: "Not eligible" (`?tab=not_eligible`) lists people who fail a hard rule with `ineligible_reason` (for example "Beyond the project's maximum distance"). "Being scored" (`?tab=scoring`) shows brand-new applications for a few seconds.

---

## 9. Payments step by step

1. `PUT /api/billing/profile/` once (name, address, 2-digit GST state code, pincode).
2. `POST /api/billing/subscriptions/` `{plan_id, coupon_code}` returns `subscription` (status `PENDING`) and `checkout`:

   ```json
   "checkout": { "provider": "razorpay-sandbox", "order_id": "order_abc", "amount": 39920, "currency": "INR",
                 "key_id": "rzp_sandbox_key", "checkout_url": "http://localhost:8000/sandbox/checkout/order_abc/?return_url=..." }
   ```

   In local development open `checkout_url` (a fake Razorpay page with a "Pay" button). With real Razorpay you would open Razorpay Checkout with `key_id` and `order_id`. Note `amount` is in **paise** here (39920 = ₹399.20).
3. The payment page sends the user back to `FRONTEND_ORIGIN/billing/return?razorpay_order_id=...&razorpay_payment_id=...&razorpay_signature=...&status=captured` (or `status=failed`, or just `status=closed` if they closed the page). On that page, optionally call `POST /api/billing/checkout/verify/` with those three values to show "Processing your payment…".
4. The plan becomes `ACTIVE` when the payment webhook reaches the backend (seconds). Poll `GET /api/billing/subscriptions/` every 2 seconds for up to 30 seconds, or wait for the "Plan active" notification on the WebSocket.

Paid verifications and skill tests return a `checkout` the same way (`POST /api/credentials/{id}/verify/`, `POST /api/assessments/`).

---

## 10. Files

**Upload** with `multipart/form-data`. Allowed types: PDF, JPG, PNG, WEBP; maximum 10 MB.

```js
await upload(`/api/conversations/${conversationId}/messages/`, { body: "Design attached", attachment: fileInput.files[0] });
await upload("/api/credentials/", { kind: "CERTIFICATE", title: "Diploma", issuer: "CEPT", year: "2018", document: file });
await upload(`/api/cases/${caseId}/evidence/`, { kind: "PAYMENT_PROOF", transaction_ref: "UPI-123", file });
```

**Download** with a normal link: `<a href={downloadUrl(`/api/messages/${id}/attachment/`)}>`. Every upload is virus-scanned in the background first. During the first seconds the download answers **400 "This file is still being checked for viruses. Try again in a minute."**: show "Checking file…" and retry.

---

## 11. Live updates (WebSocket)

Open one connection after sign-in. It delivers new notifications and chat messages instantly.

```js
const live = connectLive((event) => {
  if (event.type === "notification") addToBell(event.payload);
  if (event.type === "message") appendMessage(event.payload);
  if (event.type === "conversation") setUnread(event.payload.conversation_id, event.payload.unread_count);
});
// when the user opens a chat created after connecting:
live.subscribe(conversationId);
// on sign-out:
live.close();
```

Event payloads:

```json
{ "type": "notification", "payload": { "id": 3875, "category": "MARKETPLACE", "title": "New review",
  "body": "You received a review on Office reception desk.", "data": { "review_id": 1778 }, "created_at": "..." } }

{ "type": "message", "payload": { "id": 12, "conversation_id": 9, "sender_id": 40295, "body": "Hello",
  "has_attachment": false, "attachment_name": "", "risk_decision": "ALLOW", "created_at": "..." } }

{ "type": "conversation", "payload": { "conversation_id": 9, "unread_count": 3 } }
```

`data` in a notification tells you where to go when it is clicked: `application_id`, `project_id`, `review_id`, `case_id`, `conversation_id` and so on. The socket closes with code 4401 if the user is not signed in; reconnect after refreshing the session.

When a message has `risk_decision: "WARN"`, or a conversation has `safety_warning` set, show a yellow safety banner: "Never pay outside the agreed terms or share OTPs."

---

## 12. Status values you will display

| Thing | Values |
|---|---|
| Project `status` | `DRAFT`, `ACTIVE`, `NEGOTIATING`, `COMPLETED` (plus `is_new` for the "New" badge; `under_review` is true, for the owner only, while moderation holds the project) |
| Project `work_mode` | `ONSITE`, `REMOTE`, `HYBRID` |
| Application `status` | `PENDING`, `SHORTLISTED`, `ACCEPTED`, `REJECTED` |
| Application `outcome` | `NONE` (still running), `COMPLETED`, `ABANDONED`, `CANCELLED_AFTER_ACCEPT` |
| Profile `kyc_status` | `NONE`, `PENDING`, `VERIFIED`, `FAILED` |
| Profile `standing` | `NORMAL`, `RESTRICTED`, `BANNED` |
| Skill `level` | `SELF` (claimed), `DOCUMENT`, `CONFIRMED`, `ASSESSED`, `PLATFORM` (proven on this platform) |
| Subscription `status` | `PENDING`, `ACTIVE`, `FAILED`, `CANCELLED` |
| Plan `tier` | `STANDARD`, `INSURED`, `INSURED_PLUS` |
| Case `kind` | `DISPUTE`, `SCAM`, `CLAIM` |
| Case `status` | `OPEN`, `TRIAGE`, `AWAITING_RESPONSE`, `INVESTIGATING`, `DECISION_PENDING`, `DECIDED`, `CLOSED` |
| Privacy request `status` | `RECEIVED`, `IN_PROGRESS`, `COMPLETED`, `REJECTED`, `ON_HOLD`, `CANCELLED` |

---

## 13. Try the API without writing code

**Postman**: Import → File → `docs/api/FindMyCoworker.postman_collection.json`. Run the requests in folder "1. Getting started" first (they set the cookies); after that every request works by clicking Send. Each request has a saved example response. The collection copies the CSRF cookie into the header for you. Ids in the paths come from the demo database; if you reseeded, look up new ids with the list endpoints.

**Swagger editor**: open https://editor.swagger.io and paste `docs/api/openapi.yaml` to browse every endpoint with its example.

---

## 14. Common mistakes

| Symptom | Cause | Fix |
|---|---|---|
| Every call answers 401 right after sign-in | `credentials: "include"` missing, or app opened on `127.0.0.1` while the API is on `localhost` | Use the helper; use `localhost` everywhere |
| 403 "CSRF Failed: CSRF token missing" | No `X-CSRFToken` header, or `/api/auth/csrf/` never called | Use the helper (it does both) |
| 404 on a path that exists | Missing trailing slash | `/api/auth/me/` not `/api/auth/me` |
| 403 "An active plan is required." | User has no plan | Send them to the pricing page |
| 403 "Accept the privacy notice to continue." | Consent missing or a new notice version | Show the consent screen |
| Browser console shows a CORS error | Frontend runs on an origin the backend does not allow | Use the dev proxy, or ask to set `FRONTEND_ORIGIN` |
| Download answers 400 right after upload | Virus scan still running | Retry after a few seconds |
| Numbers look like `"250000.00"` | Money is sent as strings on purpose | Format with `Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" })` |

If something here does not match what the backend returns, ENDPOINTS.md wins: it is generated from the real backend with `python manage.py export_api_examples`.
