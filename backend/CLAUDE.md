# Find My Co-worker — rules for every session

The full build spec is `FMC_PHASE1_COMPLETE_BUILD_SPEC.md` (kept by the project owner). Deployment and operations are in `docs/PRODUCTION.md`.

## 0. How to work

1. Build strictly in the stage order of spec section 19 (stages 0–22). Each stage ends with its "Done when" tests passing. Do not start the next stage with a failing test.
2. At the end of every stage run `scripts/ci.sh`. It runs `ruff check`, `ruff format --check`, `makemigrations --check`, `pytest`, `python manage.py check --deploy --settings=config.settings.prod`, `bandit -r apps`, `pip-audit`. All must pass.
3. If a rule is impossible or contradicts another rule, stop and ask. Do not invent a workaround.
4. Never weaken a security rule to make a test pass.
5. The ranking formulas (spec section 8) and the payout formula (spec section 12.5) are exact. Implement them as written. Weights and constants come from config, never hard-coded in views or services.
6. Anything touching money, personal data or case evidence writes an audit entry. If unsure whether it does, it does.
7. Stages 0–13 build the marketplace core with the simple forms of notifications and billing. Stages 14–22 extend them without breaking earlier tests.
8. Stop after each stage for review by the project owner. Several small commits per stage.

## 1. Engineering rules

### 1.1 Code style

- Write code a strong second-year student could read in one pass. Plain functions, plain classes, obvious names.
- **No comments and no docstrings anywhere.** Names must carry the meaning. If code needs a comment to be understood, rename or split it.
- No metaclasses, no custom descriptors, no dynamic `getattr` dispatch, no monkey-patching, no signals for business logic inside one app (signals are only for crossing app boundaries, see 1.3).
- Functions stay under about 40 lines. Files stay under about 400 lines; split by topic when bigger (`services/applications.py`, `services/reviews.py`).
- Type hints only on function signatures in `services`, `selectors` and `ranking/components.py`.
- Formatting and linting: `ruff format` and `ruff check` with rules `E,F,I,B,UP,S,DJ`.
- f-strings for text, never `%` or `.format` in queries or HTML.
- Constants in `UPPER_CASE` at module top or in settings. Tunable numbers live in the database config (ranking, trust rules) or settings.

### 1.2 File roles in every app

| File | Holds | Never holds |
|---|---|---|
| `models.py` | Tables, constraints, indexes, cheap properties | Multi-step logic, notifications, requests |
| `selectors.py` | Read queries with `select_related`, `prefetch_related`, annotations | Writes |
| `services.py` | Writes and business rules, transactions, side effects via `transaction.on_commit` | Request/response objects |
| `serializers.py` | Input validation and output shape | Business rules, queries beyond a lookup |
| `views.py` | Permission classes, call serializer, call service, return response | Business rules, raw queries |
| `tasks.py` | Celery tasks that call services | Logic of their own |
| `urls.py`, `admin.py`, `apps.py` | Wiring | Logic |
| `tests/` | `test_models.py`, `test_services.py`, `test_api.py`, `factories.py` | |

A view reads as: permission, validate, call service, serialize, return.

### 1.3 Dependency direction

Apps may import only from apps listed before them:

```
core → users → notifications → billing → trust → market → verification → interactions → ranking → chat
     → cases → privacy → workez_bridge → console → sandbox
```

When a lower app must react to an upper app's event (for example, a ban in `trust` must hide messages in `chat`), the upper app sends a signal defined in `core/signals.py`, and the lower app connects a receiver in its `apps.py` `ready()`. This is the only allowed use of signals.

### 1.4 Serializers

- Always `ModelSerializer` or `Serializer`. Always an explicit `fields` list. Never `fields = "__all__"`. Never `exclude`.
- Every field a client must not set goes in `read_only_fields`.
- All serializers inherit `core.serializers.CleanModelSerializer` or `CleanSerializer`, which map every `CharField` and `TextField` to `CleanCharField` (spec section 3.5).
- Separate input and output serializers when shapes differ (`ProjectCreateSerializer`, `ProjectDetailSerializer`). Never reuse a write serializer to expose data.

### 1.5 Database

- Django ORM only. `raw()`, `extra()` and `cursor.execute` are forbidden. If a query truly needs SQL, stop and ask.
- Every foreign key used in a filter or ordering has an index. Composite indexes are declared in `Meta.indexes`, named explicitly.
- Every uniqueness rule is a database `UniqueConstraint`, not only a Python check.
- Counters are updated with `F()` expressions, never read-modify-write.
- Anything that can race (sequence numbers, capacity, quota use, audit chain head) uses `select_for_update()` inside `transaction.atomic()`.
- Side effects (notifications, socket pushes, Celery tasks, emails) run in `transaction.on_commit`.
- Primary keys: `BigAutoField` everywhere.
- Every list endpoint has a query budget test (spec section 18).

### 1.6 Errors

- Services raise `core.exceptions.RuleBroken(message)` for business-rule failures (maps to 400) and `core.exceptions.NotAllowed(message)` for permission failures (maps to 403). Views never build error responses by hand.
- 404 for objects outside the caller's scope. Never reveal that something exists.
- Messages are for end users: short, plain, no internal ids, no stack traces.

## Project notes

- The Django project lives in `job-Ez/` inside the `hello-world` repository. Run every command from `job-Ez/`.
- Local virtualenv: `.venv` (Python 3.12). Settings modules: `config.settings.dev`, `test`, `prod`.
- Lint exceptions live in `pyproject.toml` `per-file-ignores`, never as inline `# noqa` comments.

## Deviations from the spec (approved by the project owner)

- Django REST Framework is pinned to 3.17.2, not 3.16: 3.16.1 has two advisories (PYSEC-2026-3827 JSON body size limit bypass, PYSEC-2026-3828 AdminRenderer disclosure) fixed only in 3.17.2.
- `users.Account` is created in stage 0 so `AUTH_USER_MODEL` is fixed in the first migration; the rest of `users` is stage 2.
- `apps/sandbox/demo` (DEBUG-only seed tooling) uses seeded `random` for deterministic demo data; it is excluded from bandit and ruff `S311` only. Never use `random` for anything security related elsewhere; use `secrets`.
- Seed commands (`seed_demo`, `demo_ranking`, `seed_scale`) live in the `sandbox` app because it is last in the dependency order and `seed_demo --with-cases` needs every app.
- Cross-app data that flows "upwards" uses small owned tables or settings hooks instead of imports: `trust.TrackRecord` (written by ranking), `ranking.PenaltyEvent` (written by cases), `ProfileSkill.has_confirmed_credential` (written by verification), `SESSION_STATUS_SOURCES` and `RECOMMENDED_FEED_SOURCE` settings.
- `AuditEntry.actor` points at the account (users and staff), not the profile, so staff actions without a profile are attributable.
- `cases.CybercellOfficer` ties a CYBERCELL account to its agency and holds the required account expiry date (spec 14.3); the referral's `officer` field stays as specified.
- Privacy hooks into earlier apps through settings: `REQUEST_GATES` (consent and pending-erasure gate, run by core cookie authentication and the WebSocket auth) and `INACTIVE_SIGN_IN_HANDLERS` (a fresh Google sign-in during the erasure grace period reopens the account only to cancel).
- Privacy additions not named in the spec: `AgeDeclaration` (18+ confirmation), `DataRequest.CANCELLED` and `grace_ends_at`, `LegalHold.release_after` and `release_reason`, `Breach.notice_requested_by` and `notice_profile_ids` for the two-person notice rule.
- Uploads (`cases.CaseEvidence`, `chat.Message`, `verification.Credential` and `verification.CaseEvidence`) carry `scan_status`; each app scans in its own `scan_tasks.py` with an hourly sweep. Generated files (invoices, exports, evidence packs) are not scanned.
- `django-storages` and `boto3` were added for `USE_OBJECT_STORAGE`; downloads then redirect to five-minute presigned URLs on the private evidence bucket.
- `seed_demo --with-cases` runs every provider in-process (Dummy classes), like the marketplace seed; the payout webhook is applied directly with `mark_paid`. Staff demo accounts get a random password per run, printed with their TOTP setup links, and a second CLAIMS_APPROVER for the four-eyes approval.
- Frontend docs in `docs/api/` are generated from real calls: after changing the API, add or update a step in `apps/sandbox/apidocs/steps_*.py`, then run `seed_demo --reset --with-cases` and `export_api_examples`. `docs/api/api-client.js` and `docs/API_GUIDE.md` are written by hand.
- Phase 2 stage W0 (Work-Ez link) adds the `workez_bridge` app after `privacy`, a `subscription_changed` signal sent by billing, and custom simplejwt token classes in `core/jwt.py` (simplejwt cannot add a `kid` header). Outbound Work-Ez webhook bodies are built at send time from current state, so a late retry never sends stale plan data. The internal API also refuses a signature it has already seen (replay cache) and future timestamps beyond 60 s.
- Work-Ez stage W20 adds a `staff` claim to access tokens (true only for staff accounts) and the internal `POST /internal/workez/data-access/` endpoint, which records a `PersonalDataAccess` row (reason `SUPPORT_TICKET`, page prefixed `workez:`) for every request a staff member makes inside a Work-Ez workspace under the owner's support grant.
