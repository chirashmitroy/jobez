# JobEz

A city-wide work marketplace. One account does both sides: businesses post
projects, skilled people apply and get ranked for them.

```
jobez/
├── backend/     Django + DRF + Channels API
├── frontend/    React + TypeScript + Vite + GSAP
└── README.md    this file
```

`/` is the landing page. `/app` is the product, talking to the backend over
real cookies, CSRF and a WebSocket. Nothing is mocked.

---

## Run it

Two processes: the backend on **port 8000**, the frontend on **port 3000**.
Start the backend first.

### Install once

- **[Python 3.12](https://www.python.org/downloads/)** — tick **"Add python.exe to PATH"** in the installer
- **[Node.js LTS](https://nodejs.org)**
- **[PostgreSQL 16](https://www.postgresql.org/download/)** — remember the password you set

Restart your editor afterwards so it picks up the new PATH.

> Python 3.13 and 3.14 work, but 3.12 is what the backend targets and is the
> least likely to hit a package without a prebuilt wheel.

### Create the database

Open **SQL Shell (psql)** from the Start menu. Press Enter four times to accept
the defaults, type your postgres password, then:

```sql
CREATE USER fmc WITH PASSWORD 'fmc';
CREATE DATABASE fmc OWNER fmc;
```

### Start the backend

In a terminal in `backend/` — on Windows use **Command Prompt**, not PowerShell:

```bash
python -m venv .venv
.venv\Scripts\activate                 # macOS/Linux: source .venv/bin/activate
pip install -r requirements/dev.txt
copy .env.example .env                 # macOS/Linux: cp .env.example .env

python manage.py migrate                 --settings=config.settings.local
python manage.py seed_demo --with-cases  --settings=config.settings.local
python manage.py runserver 8000          --settings=config.settings.local
```

`seed_demo` takes a few minutes and ends by printing the demo logins. The last
command must print **`Starting ASGI/Daphne`** — see
[why that flag matters](#why---settingsconfigsettingslocal).

Leave it running. Check http://localhost:8000/api/health/

### Start the frontend

A second terminal, in `frontend/`:

```bash
npm install
npm run dev
```

It must come up on **port 3000**. Then open **http://localhost:3000**.

### With Docker instead

Closest to production — runs the real Celery worker and beat, and needs none
of the Python or PostgreSQL setup above:

```bash
cd backend
cp .env.example .env
docker compose up -d
docker compose exec web python manage.py seed_demo --with-cases
```

Frontend the same way (`cd frontend && npm install && npm run dev`).

---

## Signing in

Production uses Google. This build also accepts the seeded demo accounts via
`POST /api/auth/dev-login/`, which only exists while `ENABLE_DEV_ENDPOINTS=true`.
They are listed on the sign-in page — click one.

| Account | Side | Good for |
|---|---|---|
| `omkar@demo.fmc.local` | Business | Posted projects, 37 ranked applicants, hiring |
| `varun@demo.fmc.local` | Worker | Find work, Discover swipe deck, applying |
| `riya@demo.fmc.local` | Worker | Shown as rising talent |
| `rekha@demo.fmc.local` | Worker | Remote projects |
| `kavita@demo.fmc.local` | Business | Has a paid protection claim |
| `neha@demo.fmc.local` | Worker | Has a won dispute |

**Live chat:** open a second window in incognito, sign in as the other person,
and message between them. Messages arrive with no refresh.

**Phone verification** sends no real SMS — the backend's sandbox keeps an inbox
at **http://localhost:3000/sandbox/sms/**, and your code is the newest message.

**Payments** are a sandbox gateway. "Continue to payment" opens it; choose
success and the subscription activates.

---

## A five-minute demo route

1. **Landing page** at `/` — scroll it.
2. Sign in as **Omkar** → **Posted** → *Showroom interior fit-out*.
3. The ranked applicants screen: match scores, the server's own reasons as
   chips, warnings in amber, *Why this rank?* for the six-component breakdown,
   and a *Not eligible* tab with the real hard-rule failures.
4. **Start chat** on the top applicant.
5. Second window, incognito, sign in as **Varun** → **Chats** → message back
   and forth. It is live.
6. As Varun: **Find work** → open a brief → **Apply**; or **Discover** to swipe.
7. As Omkar: **Posted → New project** to post one.

To show the whole onboarding chain from zero you need an account with no
consent, profile, phone or plan. Create one:

```bash
python manage.py shell --settings=config.settings.local
>>> from apps.users.models import Account
>>> Account.objects.create_user(email="demo-fresh@demo.fmc.local")
```

Then sign in with that email via "Use another seeded email". You will walk
consent → name → phone → plan → checkout → the app.

---

## How the two halves are wired

**The port matters.** The backend's `FRONTEND_ORIGIN` defaults to
`http://localhost:3000`, and that single value drives both `CSRF_TRUSTED_ORIGINS`
and `CORS_ALLOWED_ORIGINS`. `vite.config.ts` pins port 3000 with
`strictPort: true` for exactly that reason — on Vite's usual 5173 every
state-changing request fails CSRF.

Vite proxies `/api`, `/ws` and `/sandbox` to port 8000, so the browser treats
the API as same-origin. The HttpOnly session cookies then work with no CORS.

**The gate chain.** After sign-in the backend decides what the user still owes
before the product opens:

```
deletion → consent → profile → phone → plan → ready
```

`src/app/state/session.tsx` reads those flags and routes accordingly, so
reloading mid-onboarding resumes in the right place.

### Why `--settings=config.settings.local`

An additive settings module: it imports `dev` and changes nothing about how the
API behaves. It swaps five things so the backend runs with no Redis, no Celery
worker and no Docker:

| | normally | with `local` |
|---|---|---|
| cache | Redis | local memory |
| chat / notification channels | Redis | in-memory |
| background tasks | Celery worker | run inline |
| `runserver` | HTTP only | ASGI, so WebSockets work |
| PDF rendering | WeasyPrint + GTK | Pillow, **only if** GTK is missing |
| File type checks | libmagic | byte signatures, **only if** libmagic is missing |

The ASGI row is the one that bites. Plain `runserver` on the stock settings
answers **404 to every WebSocket**, which looks like chat and the notification
bell being silently broken. If the startup banner does not say
**`Starting ASGI/Daphne`**, the flag is missing.

---

## Troubleshooting

**`OSError: cannot load library 'libgobject-2.0-0'`**
WeasyPrint needs the GTK runtime, which Windows does not ship.
`config.settings.local` substitutes a Pillow renderer. Invoices and evidence
packs still download and open — as plain text rather than the styled template.
Use Docker for the real layout.

**`ImportError: failed to find libmagic`**
Same cause. The clean fix is one command:

```bash
pip install python-magic-bin
```

If that has no wheel for your Python, `config.settings.local` falls back to
identifying files by their leading bytes. It covers every format the app
accepts (pdf, jpeg, png, webp, zip/docx/xlsx) and rejects anything else, so a
file renamed to disguise its type is still refused.

**`'python' is not recognized`** — "Add python.exe to PATH" wasn't ticked.
Reinstall Python with that box checked.

**`Activate.ps1 cannot be loaded`** — you're in PowerShell. Switch the VS Code
terminal to Command Prompt (the **˅** next to `+`), or run
`.venv\Scripts\activate.bat`.

**`password authentication failed for user "fmc"`** — the two SQL lines above
didn't run. Run them again in SQL Shell.

**Frontend starts on 5173** — something else holds 3000. Free it; the app will
not work on another port.

**Chat and the bell never update** — the backend isn't on ASGI. Look for
`Starting ASGI/Daphne` in its output.

**`{"status":"ok","beat":"stale"}`** at `/api/health/` is normal without Docker
— nothing schedules periodic tasks when there is no Celery beat. It does not
affect anything you will demo.

---

## Known gaps

- `public/ProjectShowcaseImg/` wants seven screenshots (`web.png`, `uiux.png`,
  `video.png`, `branding.png`, `social.png`, `ai.png`, `automation.png`). Any
  that are missing render as a labelled panel rather than a broken image.
- Disputes and cases exist in the backend and in the seed data, but have no
  screen in this frontend; they surface only through notifications.
- Google sign-in is disabled locally — it needs a Google client id.

---

## Adding this to your repo as a branch

From inside the folder holding `backend/` and `frontend/`:

```bash
git checkout -b jobez-fullstack
git add .
git commit -m "JobEz: frontend wired to the backend"
git push -u origin jobez-fullstack
```

Run `git status` before committing. The `.gitignore` here already excludes
`node_modules/`, `.venv/`, `backend/media/` and `.env`; none of those should
appear.

`backend/samples/` is ~20 MB of database dumps that shipped with the backend.
Fine for GitHub, but if you would rather not carry them, add `backend/samples/`
to `.gitignore` **before** the first commit — once committed they stay in the
history.
