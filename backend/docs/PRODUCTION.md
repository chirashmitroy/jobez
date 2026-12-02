# Find My Co-worker and Work-Ez — Production Guide

Part A covers the FMC backend. Part B covers Work-Ez. Keep this file at `docs/PRODUCTION.md` in both repositories.

# Part A — FMC backend

Keep this file at `docs/PRODUCTION.md`. It is the checklist and runbook for deploying and operating the backend built from `FMC_PHASE1_COMPLETE_BUILD_SPEC.md`. Update it whenever infrastructure changes.

---

## 1. Architecture

```mermaid
flowchart LR
  U[Browser / app] --> CDN[CDN + WAF]
  CDN --> LB[Load balancer<br/>TLS, WebSocket upgrade]
  LB --> WEB[web: gunicorn + uvicorn workers<br/>config.asgi]
  WEB --> PG[(PostgreSQL<br/>via PgBouncer)]
  WEB --> RC[(Redis cache)]
  WEB --> RCH[(Redis channels)]
  WEB --> S3[(Object storage<br/>private buckets)]
  WEB --> RB[(Redis broker)]
  RB --> W1[worker: default]
  RB --> W2[worker: scoring]
  RB --> W3[worker: trust]
  RB --> W4[worker: alerts]
  BEAT[beat: single instance] --> RB
  W1 & W2 & W3 & W4 --> PG
  W1 --> EXT[Payment, SMS, KYC,<br/>DigiLocker, assessment]
```

| Process | Command | Notes |
|---|---|---|
| web | `gunicorn config.asgi:application -k uvicorn.workers.UvicornWorker -w 4 -b 0.0.0.0:8000 --timeout 30 --graceful-timeout 30` | Stateless; HTTP and WebSocket in one ASGI app |
| worker-default | `celery -A config worker -Q default -c 4 --max-tasks-per-child 500` | notifications, billing, cases, privacy, PDFs |
| worker-scoring | `celery -A config worker -Q scoring -c 4` | scoring and re-scoring |
| worker-trust | `celery -A config worker -Q trust -c 2` | risk, ban cascade, snapshots, evidence packs |
| worker-alerts | `celery -A config worker -Q alerts -c 2` | saved-search alerts, broadcasts |
| beat | `celery -A config beat` | exactly one instance, always |
| release | `python manage.py migrate --noinput && python manage.py check --deploy` | run once per deploy before new web processes start |

---

## 2. Hosting

- **Region: India.** Run the database, object storage, backups, Redis and log storage in an Indian region (for example AWS `ap-south-1` Mumbai, with `ap-south-2` Hyderabad for backup copies). This matches the data-localisation design in the privacy spec and keeps security logs in India.
- Managed services are strongly preferred over self-hosted: managed PostgreSQL, managed Redis, object storage, a container platform (ECS Fargate, or a similar managed container service), managed certificates.
- Suggested starting size (adjust with load):

| Component | Start |
|---|---|
| web | 2 tasks × 1 vCPU / 2 GB |
| workers | 1 task per queue × 1 vCPU / 2 GB |
| beat | 1 task × 0.25 vCPU / 0.5 GB |
| PostgreSQL | 2 vCPU / 8 GB, 100 GB gp3, Multi-AZ, PgBouncer (or RDS Proxy) |
| Redis | two small instances: one for cache + channels, one for the Celery broker |
| Storage | two private buckets: `fmc-media` (uploads) and `fmc-evidence` (case evidence and packs) |

---

## 3. Environments

| Environment | Purpose | Sandbox | Data |
|---|---|---|---|
| local | development | on | seed_demo |
| staging | pre-release testing, demos, provider test keys | on | seed_demo, never real users |
| production | live | **off (enforced by settings)** | real |

Staging mirrors production infrastructure at smaller size. Every release goes to staging first.

---

## 4. Configuration and secrets

- Secrets live in a secrets manager (AWS Secrets Manager or SSM Parameter Store), injected as environment variables at container start. Never in the image, the repository, or logs.
- `.env.example` in the repository lists every variable with safe local values.
- Production must set, at minimum: `SECRET_KEY`, `DATABASE_URL`, `REDIS_URL` (and broker URL if split), `GOOGLE_CLIENT_ID`, `FRONTEND_ORIGIN`, `ALLOWED_HOSTS`, `ADMIN_URL`, `DEVICE_SALT`, `EVIDENCE_SIGNING_KEY`, payment, payout, SMS, KYC, DigiLocker, assessment and captcha credentials and webhook secrets, company GST details, grievance officer details, storage bucket names.
- Required values: `DEBUG=False`, `ENABLE_SANDBOX=False`, `ENABLE_DEV_ENDPOINTS=False`, `COOKIE_SECURE=True`, `NUM_PROXIES` set to the real proxy count.
- Rotation: `SECRET_KEY` and signing keys yearly or on suspicion (use Django's `SECRET_KEY_FALLBACKS` for a smooth rotation), provider keys per provider policy, database passwords every 90 days.

---

## 5. Build and deploy

1. CI on every push: `ruff`, tests, `bandit`, `pip-audit`, `makemigrations --check`, `check --deploy` with prod settings.
2. Build one Docker image per commit (multi-stage, non-root user, `python:3.12-slim` base, WeasyPrint system libraries installed, no build tools in the final image). Tag with the commit SHA.
3. Scan the image (for example Trivy) and fail on critical vulnerabilities.
4. Deploy to staging, run the smoke tests (section 13), then promote the same image to production.
5. Production deploy order:
   1. Run the release task (migrations and deploy checks).
   2. Rolling update of web (health check `/api/health/` must pass before old tasks stop).
   3. Restart workers (they finish current tasks; `--graceful` shutdown).
   4. Restart beat last.
6. Rollback: redeploy the previous image tag. Migrations must be backward compatible for one release (see 6.3), so rollback never needs a reverse migration.
7. `collectstatic` runs at image build; static files served from object storage or the CDN (only the Django admin/console uses static files).

---

## 6. Database

### 6.1 Setup

- PostgreSQL 16, encryption at rest, TLS required (`sslmode=require`), no public access.
- PgBouncer in transaction mode; set `USE_PGBOUNCER=true` (disables server-side cursors).
- Separate database users: `fmc_app` (read/write on app tables), `fmc_migrate` (DDL, used only by the release task), `fmc_readonly` (reporting).

### 6.2 Backups

- Automated daily snapshots, 35-day retention, point-in-time recovery on.
- Weekly snapshot copied to a second Indian region, 90-day retention.
- Restore drill every quarter into an isolated environment; record the time taken.

### 6.3 Safe migrations

- Add columns as nullable or with a database default first; backfill in a data migration or command; add constraints in a later release.
- Create indexes on large tables with `AddIndexConcurrently` (`django.contrib.postgres.operations`) in a migration with `atomic = False`.
- Never rename or drop a column in the same release that stops using it; drop it one release later.
- Large tables to watch: `ApplicationScore`, `RankingEvent`, `Message`, `Notification`, `NotificationDelivery`, `AuditEntry`, `RiskAssessment`. Tune autovacuum for them (lower `autovacuum_vacuum_scale_factor`, for example 0.05).
- When `RankingEvent` passes about 50 million rows, move it to monthly range partitions.

---

## 7. Redis

- Cache and Channels can share an instance at the start (DB 0 and 2); the Celery broker gets its own instance with persistence (AOF) so queued tasks survive restarts.
- Celery settings: `task_acks_late=True`, `task_reject_on_worker_lost=True`, `worker_prefetch_multiplier=1`, broker `visibility_timeout` longer than the longest task (set 3600 s).
- Evict policy: cache instance `allkeys-lru`; broker instance `noeviction`.

---

## 8. Files and evidence storage

- `django-storages` with S3 (or equivalent). Both buckets private, block public access, server-side encryption, TLS-only bucket policy.
- Downloads use short-lived pre-signed URLs (5 minutes) issued only after the permission check in the view.
- `fmc-evidence`: versioning on, and Object Lock in compliance mode with a retention period matching `case_files` retention, so evidence and evidence packs cannot be altered or deleted even by administrators. Lifecycle rules delete only after the lock expires and the retention job agrees.
- Upload scanning: run ClamAV as a separate service; the upload service marks files `pending_scan`, a `default` queue task scans them, and files are downloadable only when `clean`. Infected files are quarantined and the uploader's account is flagged.

---

## 9. Edge: load balancer, CDN and WAF

- TLS 1.2+ only, certificates auto-renewed, HTTP redirected to HTTPS, HSTS (already sent by Django).
- WebSocket upgrade enabled on `/ws/`, idle timeout 300 s; the client reconnects.
- Request body limit 11 MB (uploads are 10 MB).
- WAF managed rule sets (common, known bad inputs, IP reputation) plus rate rules on `/api/auth/`, `/api/public/` (Phase 2) and webhook paths.
- Webhook paths: allow-list the providers' published IP ranges where they publish them; signatures are still verified in Django.
- Staff console (`ADMIN_URL`): restrict by IP to the office VPN, plus per-agency networks for cyber cell officers (also enforced in Django).
- `/sandbox/` blocked at the edge in production as a second guard.
- Pass the real client IP in `X-Forwarded-For`; set `NUM_PROXIES` to match the number of proxies in front of Django.

---

## 10. Observability

| What | How |
|---|---|
| Errors | Sentry (or similar) with `send_default_pii=False`, and a `before_send` hook that strips cookies, auth headers and request bodies |
| Logs | JSON logs to the platform log service in the Indian region; retention at least 1 year (never under 180 days); access limited to engineers on call and the privacy officer |
| Metrics | request rate, p95 latency per endpoint group, 5xx rate, Celery queue length and task age per queue, task failure rate, DB connections, CPU and memory, Redis memory, WebSocket connections |
| Uptime | external check on `/api/health/` every minute from two locations |
| Business checks | daily: payments captured vs subscriptions activated (reconciliation gaps), payouts pending approval, cases past SLA, data requests due within 7 days |

Alerts (page the on-call engineer):

| Alert | Threshold |
|---|---|
| Health check failing | 2 consecutive minutes |
| 5xx rate | above 2 percent for 5 minutes |
| p95 latency (API) | above 1.5 s for 10 minutes |
| Queue age `scoring` or `default` | oldest task older than 5 minutes |
| Beat not running | no beat heartbeat task in 10 minutes |
| Webhook failures | more than 5 signature or processing failures in 10 minutes |
| Reconciliation gap | any payment captured without an active subscription after 30 minutes |
| Audit chain | `verify_audit_chain` nightly reports a broken link |
| Disk / DB storage | above 80 percent |

---

## 11. Security operations

- Infrastructure access through SSO with MFA; no shared accounts; servers reachable only through the provider's session manager, never public SSH.
- Least-privilege IAM roles per process (web can read and write media, only the trust worker can write evidence packs, nothing can delete from the evidence bucket).
- Monthly dependency update window; `pip-audit` and image scan in CI block known critical issues.
- External penetration test before launch and yearly after, including the staff console and cyber cell access.
- Quarterly access review: staff roles, cyber cell officers and agency expiry dates, IAM users.
- Run `verify_audit_chain` nightly and `verify_evidence_pack` on every pack before handover.

---

## 12. Incident response

### 12.1 Severity

| Level | Examples | Response |
|---|---|---|
| SEV1 | outage, data breach, payment or payout malfunction, evidence tampering | immediate, all hands |
| SEV2 | partial outage, queue backlog affecting scoring or notifications, provider down | within 30 minutes |
| SEV3 | degraded feature, single tenant problem | next working day |

### 12.2 Runbook

1. Acknowledge the alert; open an incident record (time, reporter, summary).
2. Contain: disable the affected feature (feature settings), block traffic at the WAF, rotate exposed secrets, revoke sessions (blacklist all refresh tokens with the provided management command), pause payouts (`PAYOUTS_PAUSED=true`).
3. Preserve evidence: do not delete logs or instances; snapshot affected volumes and databases.
4. Assess whether personal data was affected. If yes, create a `Breach` record in the console immediately.
5. Reporting (confirm current obligations with your lawyer before launch and keep the contacts below filled in):
   - Cyber security incidents of the types listed in CERT-In's 2022 directions must be reported to CERT-In within 6 hours of being noticed.
   - Personal data breaches must be reported to the Data Protection Board of India and to affected users as required by the DPDP Act and its rules.
   - Record every report's time and reference in the `Breach` record.
6. Recover, verify with smoke tests, write a post-incident review within 5 working days.

| Contact | Details |
|---|---|
| On-call engineer | fill in |
| Grievance / privacy officer | fill in |
| Legal counsel | fill in |
| CERT-In reporting | fill in current address from cert-in.org.in |
| Payment provider support | fill in |

---

## 13. Smoke tests after every deploy

Run against staging, then production (production uses a dedicated test account and a ₹1 plan only visible to staff):

1. `/api/health/` returns ok.
2. Google sign-in and `auth/me/`.
3. Feed loads; applicants list for a known project loads in under 500 ms.
4. A WebSocket connects and receives a test notification.
5. A Celery round trip (`manage.py ping_workers` sends a task to every queue and waits for results).
6. Staff console login with 2FA.
7. After provider go-live: a ₹1 checkout, webhook activation, refund and credit note.

---

## 14. Provider go-live checklist

| Provider | Before switching from sandbox |
|---|---|
| Payments (for example Razorpay) | KYC of the business approved; live keys in secrets; webhook URL `https://<domain>/api/billing/webhook/` with its secret; events: payment captured and failed, refund processed; test ₹1 payment and refund |
| Payouts (for example RazorpayX) | Current account linked and funded; payout webhook configured; beneficiary validation enabled; `CLAIM_SECOND_APPROVAL_AMOUNT` set; start with `PAYOUTS_PAUSED=true` and unpause after a ₹1 test payout |
| SMS | Register the business, sender ID (header) and OTP template on the TRAI DLT platform through the SMS provider; template ids in settings; test delivery on major networks |
| DigiLocker | Partner or requester onboarding approved; production client id, secret and redirect URI registered |
| KYC | Provider contract, production keys, name-match settings reviewed |
| Assessments | Vendor contract, skills mapped to vendor tests, webhook secret, proctoring on |
| GSTIN lookup | Provider or GST Suvidha Provider access, rate limits known |
| Captcha (Phase 2 public pages) | Site key and secret |

After all switches: `ENABLE_SANDBOX=False` (settings already refuse otherwise), and confirm `/sandbox/` returns 404.

---

## 15. Scheduled jobs

| Job | Schedule | Queue |
|---|---|---|
| `reconcile_pending_payments` | every 10 min | default |
| `expire_abandoned_checkouts` | hourly | default |
| `renewal_reminders` | daily 09:00 IST | default |
| `recompute_profile_stats` | daily 02:00 | scoring |
| `refresh_platform_mean_rating` | daily 02:30 | scoring |
| `detect_review_rings` | daily 03:00 | trust |
| `detect_shared_devices` | hourly | trust |
| `expire_strikes` | hourly | trust |
| `case_sla_watch` | every 15 min | default |
| `expire_cybercell_access` | hourly | default |
| `apply_retention` | daily 04:00 | default |
| `release_expired_legal_holds` | daily 04:30 | default |
| `purge_export_files` | daily | default |
| `verify_audit_chain` | daily 05:00 | default |
| `beat_heartbeat` | every 5 min | default |

---

## 16. Scaling playbook

| Signal | Action |
|---|---|
| web CPU above 60 percent sustained | add web tasks (stateless) |
| `scoring` queue age rising | add scoring workers; check `rescore_profile` batch sizes |
| DB CPU above 60 percent | check slow query log and `EXPLAIN`; add indexes concurrently; then add a read replica for reporting and console-heavy pages |
| DB connections near limit | tune PgBouncer pool size before adding DB capacity |
| Redis memory above 70 percent | split cache and channels; raise instance size |
| Many WebSocket connections | scale web tasks; Channels groups live in Redis so no sticky sessions are needed |
| `RankingEvent`, `Notification` growth | partition by month; move old partitions to cheaper storage per retention |

---

## 17. Disaster recovery targets

| Target | Value |
|---|---|
| RPO (maximum data loss) | 5 minutes (point-in-time recovery) |
| RTO (time to restore service) | 4 hours |
| Evidence storage | cannot be lost or altered (versioning plus Object Lock, cross-region copy) |

Full-region failure plan: restore the latest cross-region snapshot in the backup region, redeploy the same image, switch DNS. Practise once a year.

---

## 18. Operational management commands

| Command | Use |
|---|---|
| `verify_audit_chain [--stream]` | check the tamper-evident log |
| `verify_evidence_pack <path>` | check an evidence pack's manifest and signature |
| `rescore_open_applications [--project-type]` | after ranking config changes |
| `revoke_all_sessions [--profile]` | incident containment |
| `ping_workers` | smoke test |
| `export_gst_report --month YYYY-MM` | same as the console export |
| `apply_retention --dry-run` | preview retention effects |

---

# Part B — Work-Ez

Work-Ez is built from `WORKEZ_BUILD_SPEC.md`. Everything in Part A about regions, secrets, CI, images, edge security, observability, incident response and backups applies to Work-Ez too. This part adds what is specific to Work-Ez: cells, schemas per workspace, the plugin sandbox, the widget origin and progressive migrations.

## B1. Architecture and cells

A **cell** is one complete Work-Ez stack: web, workers, beat, PostgreSQL, Redis, sandbox runner pool. Launch runs one cell (`in-1`) in the Indian region. The edge router reads the workspace id from `/api/w/<workspace_id>/` and forwards to the cell recorded in `Workspace.cell` (lookup cached at the edge or a tiny router service reading the public `Workspace` table through a read-only API).

| Process | Command or image | Notes |
|---|---|---|
| web | `gunicorn config.asgi:application -k uvicorn.workers.UvicornWorker -w 4` | stateless |
| worker-events | `celery -A config worker -Q events,rules -c 8` | outbox dispatch, rules; scale first |
| worker-gates | `celery -A config worker -Q gates -c 2` | plugin gates, compatibility runs |
| worker-assistant | `celery -A config worker -Q assistant -c 2` | LLM calls |
| worker-heavy | `celery -A config worker -Q merge,reports -c 2` | merges, exports, reports |
| worker-rollout | `celery -A config worker -Q rollout -c 2` | schema migrations, index builds, staging refresh (image includes `pg_dump`/`pg_restore`) |
| worker-default | `celery -A config worker -Q default -c 4` | notifications, PDFs, misc |
| beat | `celery -A config beat` | exactly one per cell |
| sandbox runner | separate image (`runner/`) | 2+ instances behind an internal load balancer |
| widget origin | static bucket + CDN on a separate registrable domain | no server code |

Starting size per cell: web 2 × 1 vCPU / 2 GB; each worker group 1 × 1 vCPU / 2 GB; PostgreSQL 4 vCPU / 16 GB, 200 GB, Multi-AZ; Redis two small instances (cache + channels, broker); sandbox runner hosts 2 × 4 vCPU / 8 GB.

## B2. Sandbox runner hosting

- Dedicated hosts or a dedicated node pool used for nothing else. Containers run with the gVisor `runsc` runtime (for example Kubernetes with a `RuntimeClass` for `runsc`, or containerd configured with `runsc` on plain hosts).
- Network: the runner service accepts jobs only from Work-Ez workers and web on an internal network, and can reach only the Work-Ez plugin API endpoint. Job containers have no network interface at all. Egress to the internet, the database and Redis is blocked by security groups and network policy.
- Warm pool: `RUNNER_WARM_POOL` containers (start 20 per host). Each container serves one job, then is destroyed and replaced.
- Limits enforced by the runner: per-job CPU, memory, pids, tmpfs size, wall-clock timeout; host-level limit on concurrent jobs.
- Images: the job image contains only Python 3.12, the allowed standard library and `workez_sdk`; rebuilt monthly and on security advisories, scanned in CI.
- Logs: runner logs job id, workspace id, plugin key and version, limits hit, duration; never handler data.

## B3. Widget origin

- Separate registrable domain (for example `workez-usercontent.in`), never a subdomain of the app domain, so browsers treat it as a different site.
- Served from a private bucket through the CDN with fixed response headers from `WORKEZ_BUILD_SPEC.md` section 9.9 (content security policy without network access, `nosniff`, `frame-ancestors` limited to the app origin).
- Uploads to this bucket happen only from the promotion task, with an IAM role that can write only under `/<workspace_id>/<plugin_key>/<version>/`.

## B4. Database

- One PostgreSQL database per cell with a `public` schema and one schema per workspace (plus staging and short-lived `gate_*` schemas).
- PgBouncer in transaction mode; `USE_PGBOUNCER=true`.
- Roles: `workez_app` (DML on all workspace schemas, no DDL), `workez_migrate` (DDL, used by rollout worker and release task), `workez_staging` (used only by staging refresh), `workez_readonly` (ops reporting on the public schema only).
- Autovacuum tuned for high-churn tables in every schema (`OutboxEvent`, `StockMove`, `StockLevel`, `PluginRecord`, `PluginRun`, `Notification`).
- Watch: total schema count per cell (plan a new cell around 5,000 workspaces or when migration waves exceed 60 minutes), database size, connections, slow queries per schema.
- Nightly job drops `gate_*` schemas older than 2 hours.

### B4.1 Backups and restores

- Same as Part A: daily snapshots with point-in-time recovery, 35-day retention, weekly cross-region copy.
- **Single-workspace restore** (for a customer's mistake or a bad merge beyond its undo window): restore the latest snapshot to a temporary instance, `pg_dump --schema=ws_<hex>` from it, restore into a new schema `ws_<hex>_restore` in the cell, let the owner verify through a temporary staging-style workspace, then swap schemas in a maintenance window. Document every use in the incident log.

### B4.2 Moving a workspace to another cell

1. Announce a 15-minute window to the owner; set the workspace to maintenance (read-only).
2. Dump the live and staging schemas; restore into the target cell; copy attachments' storage prefix.
3. Verify row counts and the tenant audit chain in the target.
4. Update `Workspace.cell`; purge the edge cache entry.
5. Lift maintenance; keep the source schema for 7 days, then drop.

## B5. Releases

1. CI: tests, isolation suite, rollout tests, `bandit`, `pip-audit`, image scans for web and runner.
2. Deploy to the staging cell; run smoke tests and load scenarios for changed areas.
3. **Plugin compatibility run** in production: `manage.py plugin_compat_run --release <tag>`. Workspaces with failing plugins are excluded from the waves until fixed.
4. Deploy new code (works with old and new schemas, by the expand-and-contract rule).
5. **Migration waves**: `manage.py rollout_migrations --wave 0` (internal workspaces), then `--wave 1` (5 percent), `--wave 2` (25 percent), `--wave 3` (all). Check the ops admin rollout page and error rates between waves. A failure stops the wave automatically; fix forward or roll back code (old code still works with expanded schemas).
6. Contract migrations (removing old structure) ship only in a later release after all waves completed.
7. Feature flags turn on new features per wave.

## B6. Secrets

Additional to Part A: `WORKEZ_SERVICE_SECRET` and `FMC_WEBHOOK_SECRET` (shared with FMC), `PLUGIN_RUN_TOKEN_KEY`, `SANDBOX_RUNNER_SECRET`, `CONNECTION_ENCRYPTION_KEYS`, `LLM_API_KEY`.

- Rotating `CONNECTION_ENCRYPTION_KEYS`: add the new key first in the list, deploy, run `manage.py rotate_connection_secrets` (re-encrypts every payment connection in every workspace), then remove the old key in the next deploy.
- Rotating `PLUGIN_RUN_TOKEN_KEY`: deploy with old and new keys accepted for 10 minutes, then remove the old.
- The FMC signing keys rotate as described in the FMC spec (JWKS keeps the previous key for 7 days); Work-Ez needs no change.

## B7. Observability additions

| Metric or log | Alert |
|---|---|
| Outbox lag (oldest undelivered event age) per cell | above 60 s for 5 minutes |
| Queue age per queue | `events` above 30 s; `gates`, `assistant` above 10 minutes |
| Plugin circuit breaker trips | more than 20 per hour in a cell |
| Sandbox: jobs killed for limits, pool empty events, runner errors | pool empty for more than 1 minute; runner error rate above 5 percent |
| LLM spend per day | above `LLM_DAILY_SPEND_ALERT` |
| Rollout wave failures | any |
| Isolation suite | must pass in CI; a failure blocks release |
| Workspace lock webhooks from FMC | signature failures above 5 in 10 minutes |
| Gate scratch schemas count | above 50 |
| Per-workspace API rate limit hits | top 10 workspaces daily report |

## B8. Incident runbooks (Work-Ez specific)

| Situation | Immediate actions |
|---|---|
| Suspected sandbox escape or plugin abuse | Set `PLUGINS_KILL_SWITCH=true` in the affected cell; isolate runner hosts; rotate `PLUGIN_RUN_TOKEN_KEY` and `SANDBOX_RUNNER_SECRET`; preserve runner hosts for investigation; follow Part A incident steps (CERT-In and DPDP reporting if data was affected) |
| Suspected cross-workspace data exposure | Treat as a personal data breach (Part A section 12); disable the affected endpoint or task by feature flag; run the isolation suite against production code; identify affected workspaces from audit and access logs; notify owners (they are the data owners) |
| LLM provider outage or runaway spend | Set `ASSISTANT_PAUSED=true`; builds queue and resume later; live plugins are unaffected |
| Bad migration wave | Wave stops automatically; keep remaining waves paused; fix forward or roll back code; never run contract migrations during an incident |
| Outbox backlog | Scale `worker-events`; check for one workspace flooding (per-workspace caps); temporarily disable its offending plugin |
| Payment webhook failures for a business | Check the connection's signature failures in the ops admin; the business may have rotated its webhook secret; ask the owner to update the connection |

## B9. Scheduled jobs (per cell)

| Job | Schedule | Queue |
|---|---|---|
| `dispatch_outbox_scheduler` | every 2 s | events |
| `reconcile_workspace_plans` | every 15 min | default |
| `drop_stale_gate_schemas` | hourly | rollout |
| `expire_unpaid_plugin_versions` | daily | default |
| `inventory_expiry_alerts` | daily 08:00 IST | default |
| `verify_stock_levels` (rolling 1/7) | daily 03:00 | reports |
| `crm_milestone_reminders` | daily 08:30 IST | default |
| `expire_ticket_orders` | every minute | default |
| `apply_tenant_retention` | daily 04:00 | reports |
| `purge_soft_deleted` (after 30 days) | daily 04:30 | reports |
| `prune_outbox_and_plugin_runs` | daily 05:00 | reports |
| `workspace_deletion_notices` and `delete_scheduled_workspaces` | daily | rollout |
| `verify_audit_chains` (rolling slice of workspaces) | daily | reports |
| `beat_heartbeat` | every 5 min | default |

## B10. Go-live checklist (Work-Ez)

- FMC stage W0 deployed: JWKS live, parent cookie domain set, Work-Ez plans and add-ons configured, internal API reachable only internally, webhooks verified end to end.
- Widget origin domain registered, CDN headers verified with a browser test.
- Sandbox runner hosts on `runsc`, no egress verified by an attempted outbound call from a test job.
- `PLUGIN_PRICE_TABLE`, plan limits, `LLM_MODEL` and spend alert set; LLM provider agreement signed (no retention, no training).
- Data processing terms published at `DPA_TERMS_URL`.
- Load targets in the spec's section 17.2 met on the staging cell; results stored in `docs/loadtests/`.
- Isolation suite, sandbox security tests and rollout tests green on the release tag.
- On-call runbook (B8) reviewed; kill switches tested in staging.
