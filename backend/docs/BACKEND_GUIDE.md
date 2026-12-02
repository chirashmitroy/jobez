# Backend guide: which part does what, and how to work on it

Read the [README](../README.md) first to get it running. This guide explains how the code is organised, what each app is responsible for, how the main flows move through the code, and how to change things safely. The strict coding rules are in [CLAUDE.md](../CLAUDE.md).

---

## 1. The big picture

```
 Browser / app ──HTTPS──▶ Django (uvicorn, ASGI) ──▶ PostgreSQL   (all data)
        ▲                     │   │                 Redis        (cache, rate limits, Celery queue, WebSocket groups)
        └──── WebSocket ◀─────┘   └──▶ Celery workers (background jobs) ◀── Celery beat (schedule)
```

- **Django + Django REST Framework** answer the API. Every request goes view → service → model.
- **Celery** runs slow or scheduled work: scoring applicants, virus scans, PDFs, case snapshots, webhooks, SMS, nightly maintenance. Four queues: `default`, `scoring`, `trust`, `alerts`.
- **Channels** (WebSocket at `/ws/`) pushes notifications and chat messages live.
- **Sandbox** (`/sandbox/`, development only) imitates Razorpay, DigiLocker, KYC, SMS and the skill-test provider over real HTTP, so every external flow works without real accounts.

### How one request travels

Example: a worker applies to a project, `POST /api/projects/42/apply/`.

1. `apps/core/authentication.py` reads the `access` cookie, checks CSRF, and runs the privacy gate (consent given, account not pending deletion).
2. `apps/interactions/views.py` `ApplyView` checks the plan (`HasActivePlan`) and validates the body with `ApplySerializer`.
3. `apps/interactions/services.py` `apply_to_project` applies the business rules (open project, not own project, not twice, work area for on-site work), the new-account limits (`trust.services.ramp`), and the scam scorer (`trust.services.risk.assess_content`), then saves the application.
4. After the database commit, a signal (`application_submitted`) tells the ranking app to score the application in the background, and the client gets a notification.
5. The view returns the application as JSON.

Every app follows the same file roles:

| File | Holds |
|---|---|
| `models.py` | Tables and constraints |
| `serializers.py` | Input validation and output shape |
| `views.py` | Permission → validate → call a service → return JSON |
| `services.py` or `services/` | All writes and business rules |
| `selectors.py` | Read queries |
| `tasks.py` | Celery tasks (thin wrappers around services) |
| `receivers.py` + `apps.py` | Reactions to signals from other apps |
| `admin.py` | Django admin registration |
| `tests/` | Tests |

Apps may only import from apps listed before them in this order: `core → users → notifications → billing → trust → market → verification → interactions → ranking → chat → cases → privacy → console → sandbox`. When an earlier app must react to a later one, the later one sends a signal defined in `core/signals.py`.

---

## 2. What each app does

### core: shared building blocks

| File | What it does |
|---|---|
| `audit.py` | Tamper-evident audit log: every entry stores the hash of the previous one per stream (`append_audit`, `verify_chain`) |
| `exceptions.py` | `RuleBroken` (→ 400) and `NotAllowed` (→ 403); the error handler turns them into `{"detail": "..."}` |
| `authentication.py` | Cookie JWT sign-in, CSRF check, request gates |
| `serializers.py`, `fields.py`, `validators.py` | Clean text input (HTML stripped), safe URLs, upload type/size checks, GSTIN and phone validation |
| `throttles.py` | Rate limits (`DEFAULT_THROTTLE_RATES` in settings) |
| `providers.py` | `get_provider("..._CLASS")` loads a third-party adapter and refuses fake ones in production |
| `scanning.py` | Virus scanning (ClamAV), quarantine, "still scanning" refusal |
| `storage.py`, `downloads.py` | Private files on disk or S3, safe download responses |
| `geo.py` | Distance (haversine) and bounding boxes |
| `signals.py` | The cross-app signals |
| `health.py`, `tasks.py` | Health check, beat heartbeat, nightly audit verification |

### users: accounts and profiles

Google sign-in (`google.py`), cookie tokens (`services/tokens.py`, `cookies.py`), the profile, phone OTP (`services/phone.py`), KYC and GSTIN (`services/kyc.py`, `providers.py`), work areas, portfolio, localities. Staff 2FA setup command `add_staff_totp`.

### notifications: telling people things

One call, `notify(profile, "template.key", context, data)`, creates the in-app notification, pushes it over the WebSocket if the person is online, and sends SMS for important categories. Texts live in `NotificationTemplate` rows (edit them in the console); defaults are in `defaults.py`. Also user preferences, broadcasts with two-person approval, and SMS delivery reports.

### billing: money in

Plans and subscriptions (`services/subscriptions.py`), payments and webhooks (`services/payments.py`, `gateways.py`), GST invoices and credit notes with PDFs (`services/documents.py`, `gst.py`, `pdf.py`), refunds (`services/refunds.py`), coupons, upgrades and grace periods (`services/lifecycle.py`), the ledger and the guarantee reserve (`services/ledger.py`), reconciliation and the GST export command. GST is computed inclusive; CGST+SGST inside Gujarat, IGST elsewhere.

### trust: keeping scammers out

| File | What it does |
|---|---|
| `services/risk.py` | Scores every application and message for scam signals (outside-payment requests, phone numbers, duplicate text, new accounts) → ALLOW, WARN, HOLD or BLOCK; rules are rows in `RiskRule` |
| `services/ramp.py` | Daily limits for new accounts, velocity flags |
| `services/reports.py` | User reports with priority |
| `services/strikes.py` | Warning → restriction → ban ladder, appeals, lifting |
| `services/devices.py` | Device and payment fingerprints to find linked accounts |
| `services/moderation.py` | The moderation queue decisions |

### market: projects and the feed

Projects with required skills, work mode and distance rules (`services.py`), the feed with filters and "near me" (`selectors.py`, `filters.py`), lookups (skills, project types, industries), profile skills, saved searches and their alerts.

### verification: proving skills

Credentials with documents, DigiLocker import (`services/digilocker.py`), manual verification cases worked by VERIFIER staff (`services/cases.py`), paid skill tests with an external provider (`services/assessments.py`). A verified credential upgrades the profile skill's level.

### interactions: the hiring flow

Apply, pass, shortlist/accept/reject, payment notes, completing a project with outcomes (COMPLETED, ABANDONED, CANCELLED_AFTER_ACCEPT), and two-way reviews weighted by the reviewer's credibility.

### ranking: the matching algorithm

| File | What it does |
|---|---|
| `facts.py` | Gathers everything known about the project and an applicant into plain data |
| `components.py` | Pure functions, one per score part: fit, reputation (Bayesian rating), proximity, verification, proposal, responsiveness, penalties, exploration bonus, busy dampener |
| `scoring.py` | Combines them into the final 0–100 score and decides "rising talent" |
| `reasons.py` | The plain-English reason chips |
| `config.py` + `RankingConfig` rows | All weights and constants (editable in the console, versioned) |
| `services/stats.py` | `ProfileStats`: completed count, on-time rate, credibility, penalties |
| `services/scores.py` | Stores `ApplicationScore` rows, re-scores when something changes |
| `selectors.py` | The ranked page query (uses the `rank_main` index) |

Scores are recomputed automatically when an application arrives, a review is written, a credential is verified, a strike is issued, and so on (signals → `receivers.py` → Celery `scoring` queue). The formulas are exact implementations of spec section 8; change weights in `RankingConfig`, never in code.

### chat: conversations

Direct chats tied to an application, group chats, messages with attachments, unread counts, reply timing (feeds "responsiveness" in ranking), scam warnings on risky messages, live delivery.

### cases: disputes, scams and claims

| File | What it does |
|---|---|
| `services/opening.py` | Opening rules, priority, SLA, assignment to the least busy investigator |
| `services/snapshot.py` | A frozen JSON snapshot of everything about the parties at opening time |
| `services/evidence.py` | Statements and evidence with SHA-256 of the stored bytes |
| `services/flow.py` | Status changes, decisions, appeals, deadlines, penalties, bans for confirmed fraud |
| `services/claims.py` | Claim eligibility (plan and KYC on the incident date, 30-day window, amounts, cyber crime acknowledgement, linked accounts) |
| `services/assessment.py` + `payout.py` | Claim assessment with the payout-percent formula, four-eyes approval, reserve check |
| `services/payouts.py` | Bank/UPI checks, payouts, payout webhooks, recoveries |
| `services/cybercell.py`, `pack.py` | Cyber cell referrals, officer access limits, signed evidence packs |
| `selectors/timeline.py` | The "from scratch" investigation timeline |

### privacy: DPDP Act

Consent and the request gate (`gates.py`, `services/consent.py`), data requests: export, correction, grievance, nominee (`services/requests.py`, `export.py`, `registry.py`), account deletion with grace period and legal holds (`services/erasure.py`, `services/holds.py`), retention rules (`retention.py`), breach register with two-person notices, and the staff access log.

### workez_bridge: the link to Work-Ez

Work-Ez (the business workspace product) has no accounts or payments of its own; it uses FMC's.

- **Sign-in:** FMC signs access tokens with RS256 and publishes the public key at `GET /api/auth/jwks/` (`core/jwt.py`). Tokens carry `sub`, `email`, `name`, `standing`, `iss=fmc`, `aud=[fmc, workez]` and a `kid`. The access and CSRF cookies are set on `PARENT_COOKIE_DOMAIN` so both services receive them.
- **Plans:** `billing.Plan.product` is MARKETPLACE or WORKEZ. A Work-Ez subscription belongs to one workspace (`workspace_ref`) and has extra seats and spaces bought as add-ons. Work-Ez plans never give marketplace perks and have no grace period.
- **Internal API** `/internal/workez/` (`permissions.SignedInternalCall`): only from `INTERNAL_NETWORKS`, signed with HMAC-SHA256 over method, path, timestamp and body hash using `WORKEZ_SERVICE_SECRET`, at most 60 s old, each signature used once. Endpoints: `POST checkouts/` (plan, seats, spaces, plugin build), `POST quotes/` (records a plugin quote so the price paid is the price quoted), `GET workspaces/<ref>/subscription/`.
- **Webhooks to Work-Ez** (`services/events.py`): an `OutboundEvent` row per event (`subscription.activated`, `.cancelled`, `.expired`, `.extras_changed`, `plugin_purchase.paid`, `marketplace.application_accepted`), posted to `WORKEZ_WEBHOOK_URL` with `X-FMC-Event-Id`, `X-FMC-Timestamp` and `X-FMC-Signature` (HMAC of `timestamp.body` with `WORKEZ_WEBHOOK_SECRET`). The body is built at send time from the current state. Failed sends back off up to 8 tries.

### console: the staff admin

Built on Django admin at `/staff-console/`. Roles are Django groups (SUPERADMIN, MODERATOR, VERIFIER, FINANCE, INVESTIGATOR, CLAIMS_APPROVER, PRIVACY_OFFICER, CYBERCELL, SUPPORT). `permissions.py` says which role sees which page and action; `views/` holds the pages (dashboard, profile 360, queues, cases, billing, notifications, privacy, config, audit). 2FA is forced at first login; sessions end after 30 minutes idle or 8 hours. Every page showing personal data is logged.

### sandbox: development helpers

Fake providers (`views/`), webhook delivery with replay (`webhooks.py`), demo data (`demo/`) and the API documentation generator (`apidocs/`). Its URLs exist only when `ENABLE_SANDBOX=true`; production refuses to start with it on.

---

## 3. The main flows in one place

**Sign-up:** Google token → `users.services.accounts.account_for_google_claims` → cookies → consent (`privacy`) → profile, phone OTP, work areas, skills.

**Buying a plan:** `billing.services.subscriptions.start_subscription` creates a PENDING subscription and a gateway order → user pays on the gateway page → the gateway calls `POST /api/billing/webhook/` → `payments.handle_payment_webhook` (signature check, idempotent) → `capture` → subscription ACTIVE, invoice, ledger entry, notification.

**Applying and ranking:** apply (above) → `ranking.receivers` → `score_application_task` → `ApplicationScore` row → the owner's `GET /applicants/` reads stored scores in one indexed query.

**Finishing work:** owner posts outcomes → `ProfileStats` recomputed → reviews → reputation and credibility updated → that worker's open applications are re-scored.

**Scam to payout:** user reports a SCAM case → snapshot frozen, legal hold placed → investigator confirms fraud (bans the scammer and linked accounts) → claim assessed (percent formula) → two approvers → claimant adds UPI → payout sent → payout webhook → PAID, ledger entry.

**Deleting an account:** request (needs a fresh sign-in) → account off, sessions revoked → 30 days grace (sign-in again to cancel) → `run_erasure` anonymises; if a legal hold exists it waits ON_HOLD until the hold is released.

---

## 4. Background jobs (Celery beat schedule)

Defined in `config/settings/base.py` → `CELERY_BEAT_SCHEDULE`.

| Job | When | What |
|---|---|---|
| `beat_heartbeat` | every 5 min | proves the scheduler runs (shown in `/api/health/`) |
| `case_sla_watch` | every 15 min | missed response deadlines, SLA breaches, closing decided cases |
| `send_due_broadcasts_task` | every 5 min | scheduled announcements |
| `reconcile_pending_payments_task` | regularly | asks the gateway about payments whose webhook never arrived |
| `renewal_reminders_task`, `expire_abandoned_checkouts_task` | daily | billing housekeeping |
| `recompute_profile_stats_task`, `refresh_platform_mean_rating_task`, `detect_review_rings_task` | nightly | ranking statistics |
| `detect_shared_devices_task`, `expire_strikes_task` | hourly | trust housekeeping |
| `send_waiting_payouts` | every 30 min | sends approved payouts once `PAYOUTS_PAUSED` is off |
| `expire_cybercell_access` | hourly | removes expired cyber cell officers |
| scan sweeps | hourly | re-queues any upload still waiting for a virus scan |
| `apply_retention_task`, `release_expired_legal_holds`, `run_due_erasures`, `purge_export_files` | nightly | privacy housekeeping |
| `verify_audit_chain_task` | daily 05:00 | checks the audit log was not altered |
| `announce_expiries_task` | every 5 min | tells Work-Ez about Work-Ez plans that just ended (no grace) |
| `redeliver_events_task` | every 15 min | resends Work-Ez events whose delivery got lost |

---

## 5. Settings you will touch

All settings come from environment variables (`.env` locally). The important ones:

| Setting | Meaning |
|---|---|
| `DEBUG`, `ENABLE_SANDBOX`, `ENABLE_DEV_ENDPOINTS` | Development switches; production refuses them |
| `FRONTEND_ORIGIN` | The frontend's address (CORS, CSRF, WebSocket origin, return URLs) |
| `COOKIE_SECURE`, `COOKIE_DOMAIN`, `COOKIE_SAMESITE` | Sign-in cookie behaviour (`COOKIE_DOMAIN=.example.com` when frontend and API are on sibling subdomains) |
| `*_PROVIDER_CLASS`, `PAYMENT_GATEWAY_CLASS`, `FILE_SCANNER_CLASS` | Which adapter to use for each third party |
| `CLAIM_*`, `CYBERCELL_REQUIRED_AMOUNT`, `PAYOUTS_PAUSED` | Claim policy |
| `DATA_REQUEST_SLA_DAYS`, `ERASURE_GRACE_DAYS`, `POST_CASE_HOLD_DAYS`, `FINANCIAL_RETENTION_YEARS` | Privacy periods |
| `USE_OBJECT_STORAGE`, `MEDIA_BUCKET`, `EVIDENCE_BUCKET` | S3 storage instead of local disk |
| `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEY`, `JWT_PREVIOUS_PUBLIC_KEY`, `JWT_PREVIOUS_KEY_UNTIL` | RS256 signing keys and the 7-day rotation window (dev creates `.jwt-keys/` by itself) |
| `PARENT_COOKIE_DOMAIN` | Domain for the access and CSRF cookies shared with Work-Ez (for example `.example.in`) |
| `WORKEZ_*`, `INTERNAL_NETWORKS` | Work-Ez link: webhook URL and secret, internal API secret, add-on prices, allowed internal networks |

Ranking weights, risk rules, retention rules, notification texts and plans are **database rows**, edited in the staff console → Config.

---

## 6. Changing things safely

### Add an API endpoint

1. Put the rule in a service function (`services.py`) that raises `RuleBroken("Plain message")` when a rule fails.
2. Add a serializer with an explicit `fields` list (inherit `CleanSerializer` / `CleanModelSerializer`).
3. Add a view: permission → `serializer.is_valid(raise_exception=True)` → service → `Response(...)`.
4. Add the URL in the app's `urls.py` (paths end with `/`).
5. Write tests in `tests/`: the success case, every refusal message, and who may not call it.
6. Add a recording step in `apps/sandbox/apidocs/steps_*.py` and run `python manage.py export_api_examples` so the frontend docs stay complete.
7. Run `scripts/ci.sh`.

### Change the database

Edit `models.py`, run `python manage.py makemigrations <app>`, review the migration, run the tests. Seed data that must exist everywhere goes in a data migration (see `privacy/migrations/0002_defaults.py`).

### Rules that must not be broken

- No raw SQL; Django ORM only.
- Side effects (notifications, tasks, pushes) run after the commit (`transaction.on_commit`).
- Anything touching money, personal data or evidence writes an audit entry.
- Counters use `F()`; anything that can race uses `select_for_update()`.
- Never weaken a security check to make a test pass.

---

## 7. Testing

| Command | What |
|---|---|
| `scripts/ci.sh` | ruff lint, ruff format check, migrations check, all tests, production `check --deploy`, bandit, pip-audit |
| `pytest -m "not slow"` | everything except the big seed tests |
| `pytest apps/cases/tests/test_claims.py -k journey` | one test |

Useful test helpers in the root `conftest.py`: `make_member()` (a profile with a plan), `client_for(profile)` (a signed-in API client with consent and CSRF ready), `django_capture_on_commit_callbacks(execute=True)` to run after-commit work inside a test.
