# JobEz — landing page + product, wired to the real backend

One React app. `/` is the GSAP landing page. `/app/*` is the product, talking
to the Django API in `job-Ez` over real cookies, CSRF and a WebSocket.

---

## Run it

Two processes. **Backend first.**

### 1. Backend (`job-Ez`)

```bash
cd job-Ez
cp .env.example .env
docker compose up -d
docker compose exec web python manage.py seed_demo --with-cases
```

It must answer on **http://localhost:8000** — check `http://localhost:8000/api/health/`.

> **WebSockets need ASGI.** `manage.py runserver` serves HTTP only, so live chat
> and the notification bell stay silent under it. Run the app with daphne:
> `python -m daphne -b 0.0.0.0 -p 8000 config.asgi:application`
> (`docker compose up` already does this.)

### 2. Frontend

```bash
npm install
npm run dev
```

Open **http://localhost:3000**.

**The port matters.** The backend's `FRONTEND_ORIGIN` defaults to
`http://localhost:3000`, and that one value drives both `CSRF_TRUSTED_ORIGINS`
and `CORS_ALLOWED_ORIGINS`. `vite.config.ts` pins port 3000 with
`strictPort: true` for exactly that reason — on Vite's usual 5173 every
state-changing call fails CSRF.

`/api`, `/ws` and `/sandbox` are proxied to port 8000, so the browser treats the
API as same-origin and the HttpOnly session cookies work with no CORS at all.

---

## Signing in

Production is Google only. This build also lists the seeded demo accounts, which
is what makes it demonstrable without Google credentials.

| Account | Side | Good for |
| --- | --- | --- |
| `omkar@demo.fmc.local` | Client | **Ranked applicants** — owns the 37-applicant showcase project |
| `varun@demo.fmc.local` | Worker | Feed, applying, public profile (rank 1 carpenter) |
| `riya@demo.fmc.local` | Worker | The "Rising talent" badge |
| `rekha@demo.fmc.local` | Worker | Remote projects |
| `kavita@demo.fmc.local` | Client | Insured+, has a paid protection claim |
| `neha@demo.fmc.local` | Worker | Has a won dispute |

Dev sign-in only exists while the backend runs with `ENABLE_DEV_ENDPOINTS=true`.

---

## Demo route for the panel

1. **Landing page** → *Get Started* in the nav.
2. **Sign in** as `omkar@demo.fmc.local`.
3. **Posted** → *Showroom interior fit-out* → the ranked applicants screen.
   - Match percentage, the server's own reasons as chips, warnings in amber.
   - *Why this rank?* opens the six-component breakdown with bonus/penalty.
   - *Not eligible* tab shows the hard-rule failures with the real reason
     ("Beyond the project's maximum distance", "Missing a mandatory skill").
   - *Rising talent* is on Riya — a newcomer the system deliberately surfaces.
4. **Hire / Shortlist / Reject**, then **Start chat** → lands in Chats.
5. In a second browser sign in as `varun@demo.fmc.local`, open **Chats**, and
   send a message from the first window — it arrives live over the WebSocket.
6. **Posted → New project** → post one; you land on its applicants page.
7. As a worker: **Find work** (filters, search, recommended), open a brief,
   **Apply**; or **Discover** to swipe (right applies, left passes, arrow keys work).

To show the whole gate chain from zero, sign in as a brand-new account:
consent → name → phone → plan → the app.

---

## What was built

```
src/
├── Root.tsx                    router: "/" landing, "/billing/return", "/app/*"
├── app/
│   ├── Routes.tsx              routes + the gate
│   ├── api/
│   │   ├── client.ts           cookies, CSRF, 401-refresh, errors, WebSocket
│   │   ├── types.ts            response shapes, taken from the generated docs
│   │   └── hooks.ts            useResource / useAction / useDebounced
│   ├── state/
│   │   ├── session.tsx         session, gate, live socket, notifications
│   │   └── toast.tsx
│   ├── ui/                     AppShell + primitives
│   └── pages/                  15 screens
└── components/                 landing page — untouched except copy
```

### The gate

The backend reports what an account still needs on every `/api/auth/me/`, and
one `Gate` component routes on those flags in the backend's own order:

```
deletion → consent → name → phone → plan → the app
```

No screen below the gate re-checks. A backend rule change can't leave the
frontend letting someone into a screen the API will refuse.

### Things the backend enforces that the UI had to learn

- **A work area is required to apply to on-site projects.** The apply error
  surfaces above the footer (never buried in the scroll area) with a link
  straight to the work-area picker on the profile.
- **Billing details are required before the first checkout.** They are asked
  for in a step in front of payment rather than as a 400 to decode.
- **The plan activates on a provider webhook, not the redirect.** The return
  page polls, then says so plainly if it is slow.
- **`PATCH /applications/{id}/` answers `{id, status}`**, not the whole row, so
  the list patches that row in place rather than trusting the response.
- **The ranked order is the answer.** The applicants screen never sorts.

### Live updates

One WebSocket for the signed-in session, carrying new notifications, chat
messages and unread counts. The socket's message payload uses different field
names from the REST one (`conversation_id`/`sender_id` vs `conversation`/`sender`),
so it is mapped on arrival — and because the server echoes your own message back,
both paths add by id or the sender sees a double.

---

## Known gaps

- **No tests.** The flows were verified by driving a real browser against the
  real backend, not by a suite.
- **One bundle, no route-level code splitting.** The landing page's GSAP ships
  to someone who goes straight to `/app`.
- **Backend areas not surfaced yet**: KYC, DigiLocker, credentials, skill
  assessments, saved searches, disputes/claims, the privacy centre, group chat
  creation, and reviewing a finished project. The API client and types cover
  them; the screens are not built.
- **Google sign-in button is disabled locally** — it needs the backend owner's
  `GOOGLE_CLIENT_ID`.
