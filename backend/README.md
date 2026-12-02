# Find My Co-worker: backend

A marketplace where clients in India post projects (interior fit-outs, web apps, electrical work…) and skilled people apply. The backend ranks every applicant with an explainable matching algorithm, keeps scammers out, handles plans, GST invoices and refunds, resolves disputes, pays out protection claims, and follows India's data-protection law (DPDP Act 2023).

This folder is the **backend only** (Django + PostgreSQL + Redis). The frontend talks to it through a JSON API.

| You are… | Start here |
|---|---|
| Building the frontend | [docs/API_GUIDE.md](docs/API_GUIDE.md), then [docs/api/ENDPOINTS.md](docs/api/ENDPOINTS.md) |
| Working on the backend | This README, then [docs/BACKEND_GUIDE.md](docs/BACKEND_GUIDE.md) and [CLAUDE.md](CLAUDE.md) (coding rules) |
| Showing the product | [docs/SAMPLE_DATA.md](docs/SAMPLE_DATA.md) |
| Running it in production | [docs/PRODUCTION.md](docs/PRODUCTION.md) |

---

## What it can do

- **Accounts:** Google sign-in, phone OTP, KYC, GSTIN check, work areas on a map, skills, portfolio.
- **Marketplace:** post projects with required skills and distance rules; a feed with search, filters and "near me"; saved searches with alerts; apply, shortlist, hire, finish, review.
- **Ranking:** every applicant gets a 0–100 score from six parts (skill fit, reputation, distance, verification, proposal, responsiveness), plus bonuses and penalties, with plain-English reasons ("4.0 km away", "Quote far below budget"). Promising newcomers ("rising talent") get a fair slot on page 1. Page 1 of 1,000,000 applicants loads in under 50 ms.
- **Trust and safety:** scam detection on applications and chat, limits for new accounts, reports, strikes, appeals, linked-account detection, virus scanning of every upload.
- **Verification:** DigiLocker import, manual document checks, paid skill tests.
- **Chat and notifications:** live over WebSocket, plus SMS for important events.
- **Billing:** plans (Standard, Insured, Insured+), coupons, GST invoices and credit notes as PDF, refunds, upgrades, a guarantee reserve.
- **Cases:** disputes, scam reports and insured claims with frozen evidence snapshots, a full timeline, four-eyes payout approval, and signed evidence packs for the police cyber cell.
- **Privacy:** consent, data export, account deletion with legal holds, retention rules, breach register.
- **Staff console:** role-based admin with 2FA for moderators, verifiers, finance, investigators, claims approvers, privacy officers and cyber cell officers.
- **Work-Ez link:** RS256 tokens with a public key endpoint, Work-Ez plans and add-ons, a signed internal API and signed webhooks so the Work-Ez business workspace product can use FMC accounts and payments.
- **Sandbox:** fake Razorpay, DigiLocker, KYC, SMS and test providers so everything works locally without real accounts.

---

## Run it

### Option A: Docker (easiest)

Needs Docker Desktop.

```bash
cd job-Ez
cp .env.example .env
docker compose up -d                      # postgres, redis, web (port 8000), worker, beat
docker compose exec web python manage.py seed_demo --with-cases   # demo data, prints logins
```

Open http://localhost:8000/api/health/ → `{"status": "ok", ...}`.

### Option B: On your machine

Needs Python 3.12, PostgreSQL 16, Redis 7 and the system packages `libmagic1`, `libpango-1.0-0`, `libpangoft2-1.0-0`, `libharfbuzz-subset0` (for PDFs).

```bash
cd job-Ez
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements/dev.txt
cp .env.example .env                      # points at localhost postgres and redis
createdb fmc                              # user/password fmc/fmc, or change DATABASE_URL in .env
python manage.py migrate
python manage.py seed_demo --with-cases
uvicorn config.asgi:application --reload --port 8000            # API + WebSocket
celery -A config worker -Q default,scoring,trust,alerts -l info   # second terminal: background jobs
celery -A config beat -l info                                     # third terminal: scheduled jobs
```

The worker matters: scoring, virus scans, PDFs, snapshots and webhooks run there.

### Use a ready-made sample database instead of seeding

```bash
scripts/load_sample_db.sh showcase      # the full demo (about 1 MB)
scripts/load_sample_db.sh scale_20k     # 20,000 applicants on one project, for speed demos
scripts/load_sample_db.sh scale_1lakh   # 1,00,000 applicants on one project (15 MB)
```

See [docs/SAMPLE_DATA.md](docs/SAMPLE_DATA.md) for what is inside each.

---

## Where to click

| URL | What |
|---|---|
| http://localhost:8000/api/ | The API (see the frontend guide) |
| http://localhost:8000/api/health/ | Health check |
| http://localhost:8000/sandbox/ | Fake payment gateway, DigiLocker, KYC, SMS inbox, webhook log (local only) |
| http://localhost:8000/staff-console/ | Staff console (2FA required) |
| http://localhost:8000/api/schema/ | Machine-generated schema (staff only in production) |

Demo users sign in through the API with `POST /api/auth/dev-login/ {"email": "omkar@demo.fmc.local"}`. Staff accounts are printed by `seed_demo --with-cases` together with their 2FA setup links.

---

## Handy commands

All commands run from `job-Ez/` (prefix with `docker compose exec web` when using Docker).

| Command | What it does |
|---|---|
| `python manage.py seed_demo [--reset] [--with-cases]` | Demo marketplace; `--with-cases` adds scam, claim, dispute, billing and privacy journeys and staff accounts |
| `python manage.py seed_edge_cases` | Adds the ranking "edge-case lab" and checks 15 rules (needs `seed_demo` first) |
| `python manage.py demo_ranking showroom-interior-fit-out [--no-rising] [--strict] [--explain varun@demo.fmc.local] [--page 2]` | Prints the ranked applicants table |
| `python manage.py demo_case CASE-2026-000002` | Prints a case timeline |
| `python manage.py seed_scale --applicants 20000` | Load test data and timing of the ranked list |
| `python manage.py export_api_examples` | Regenerates `docs/api/` from real calls (needs `seed_demo --with-cases`) |
| `python manage.py verify_audit_chain` | Checks the tamper-evident audit log |
| `python manage.py verify_evidence_pack <zip>` | Checks an evidence pack's signature and hashes |
| `python manage.py apply_retention --dry-run` | Shows what the retention rules would delete |
| `python manage.py ping_workers` | Sends a test task to every Celery queue |
| `python manage.py revoke_all_sessions [--profile ID]` | Signs everyone (or one person) out |
| `python manage.py export_gst_report --month 2026-10` | GST report CSV |
| `python manage.py add_staff_totp <email>` | Sets up 2FA for a staff account |
| `scripts/ci.sh` | Lint, format, migrations check, tests, deploy check, security scans |

---

## Project layout

```
job-Ez/
├── config/            settings (base, dev, test, prod), URLs, ASGI/WebSocket, Celery
├── apps/
│   ├── core/          shared building blocks: audit log, errors, validators, storage, scanning, health
│   ├── users/         accounts, sign-in, profile, phone, KYC, work areas, portfolio
│   ├── notifications/ notifications, templates, SMS, WebSocket
│   ├── billing/       plans, payments, invoices, refunds, coupons, ledger
│   ├── trust/         scam scoring, limits, reports, strikes, appeals, device links
│   ├── market/        projects, skills, feed, saved searches
│   ├── verification/  credentials, DigiLocker, manual checks, skill tests
│   ├── interactions/  applications, hiring, completion, reviews
│   ├── ranking/       the matching algorithm and ranked applicants
│   ├── chat/          conversations and messages
│   ├── cases/         disputes, scams, claims, payouts, cyber cell
│   ├── privacy/       consent, data requests, erasure, retention, breaches
│   ├── workez_bridge/ the link to Work-Ez: internal API, quotes, signed webhooks
│   ├── console/       staff console pages and roles
│   └── sandbox/       fake third-party services, demo data, API doc generator
├── docs/              guides (this README links to all of them)
├── samples/           ready-made sample databases
└── scripts/           ci.sh, load_sample_db.sh
```

What each app does, and how the main flows work, is explained in [docs/BACKEND_GUIDE.md](docs/BACKEND_GUIDE.md).

---

## Tests

```bash
scripts/ci.sh                 # everything CI runs
pytest -m "not slow"          # quick run
pytest apps/ranking           # one app
```

About 510 tests, including full journeys (sign-up → pay → apply → hire → review; scam → claim → payout), a role-by-page matrix for the console, and the ranking golden test that checks every demo persona lands where the spec says.
