import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, Loader2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import type { Session } from '../api/types'
import { useAction } from '../api/hooks'
import { useSession } from '../state/session'
import { Button, Label, inputClass } from '../ui/primitives'

/**
 * Sign-in.
 *
 * Production is Google only. In local development the backend exposes
 * /api/auth/dev-login/, which signs in any seeded demo account by email — that
 * is what makes this demonstrable without Google credentials. The demo users
 * below come from the backend's SAMPLE_DATA.md; each one lands on a different
 * part of the product, which is useful when showing it to someone.
 */

const DEMO_USERS = [
  {
    email: 'omkar@demo.fmc.local',
    name: 'Omkar Shah',
    role: 'Client',
    blurb: 'Owns the showcase projects — best for ranked applicants',
  },
  {
    email: 'varun@demo.fmc.local',
    name: 'Varun Patel',
    role: 'Worker',
    blurb: 'Top-ranked carpenter — feed, applying, public profile',
  },
  {
    email: 'riya@demo.fmc.local',
    name: 'Riya Shah',
    role: 'Worker',
    blurb: 'Newcomer shown as rising talent',
  },
  {
    email: 'rekha@demo.fmc.local',
    name: 'Rekha Nair',
    role: 'Worker',
    blurb: 'Remote developer — remote projects',
  },
  {
    email: 'kavita@demo.fmc.local',
    name: 'Kavita Shah',
    role: 'Client',
    blurb: 'Insured+ client, has a paid protection claim',
  },
  {
    email: 'neha@demo.fmc.local',
    name: 'Neha Joshi',
    role: 'Worker',
    blurb: 'Has a won dispute — cases',
  },
]

export default function Login() {
  const { setSession, offline } = useSession()
  const navigate = useNavigate()
  const [email, setEmail] = useState(DEMO_USERS[0].email)
  const [custom, setCustom] = useState(false)

  const signIn = useAction(async (withEmail: string) => {
    const session = await api<Session>('/api/auth/dev-login/', {
      method: 'POST',
      body: { email: withEmail },
    })
    setSession(session)
    return session
  })

  const go = async (withEmail: string) => {
    try {
      await signIn.run(withEmail)
      // The gate in Routes.tsx reads the session and sends the user wherever
      // they still need to go (consent, onboarding, pricing, or the feed).
      navigate('/app', { replace: true })
    } catch {
      /* the error renders below */
    }
  }

  return (
    <div className="jz-app flex min-h-screen bg-paper">
      {/* Left: the pitch, so the sign-in page still looks like the product */}
      <div className="relative hidden w-[46%] flex-col justify-between overflow-hidden bg-ink p-12 text-paper lg:flex">
        <div className="font-display text-xl font-semibold tracking-tight">JOBEZ</div>

        <div>
          <p className="mb-4 font-display text-[11px] font-medium uppercase tracking-[0.2em] text-white/50">
            A city-wide work network
          </p>
          <h1 className="font-display text-5xl font-semibold uppercase leading-[0.95] tracking-tight">
            Real work.
            <br />
            Right around <span className="text-student-soft">you</span>
            <span className="text-business">.</span>
          </h1>
          <p className="mt-6 max-w-sm leading-relaxed text-white/60">
            Post work or get hired for it. One account does both sides — ranked matching, verified
            skills and direct chat, all local.
          </p>
        </div>

        <div className="flex gap-1.5">
          <span className="h-1 w-12 rounded-full bg-student" />
          <span className="h-1 w-12 rounded-full bg-business" />
          <span className="h-1 w-12 rounded-full bg-white/20" />
        </div>
      </div>

      {/* Right: sign-in */}
      <div className="flex w-full flex-col justify-center px-6 py-12 lg:w-[54%] lg:px-16">
        <div className="mx-auto w-full max-w-md">
          <div className="mb-8 lg:hidden">
            <span className="font-display text-2xl font-semibold tracking-tight">JOBEZ</span>
          </div>

          <h2 className="font-display text-3xl font-semibold uppercase tracking-tight text-ink">
            Sign in
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-ink-soft">
            Google is the only sign-in method in production. This build also accepts the seeded demo
            accounts below.
          </p>

          {offline && (
            <div className="mt-6 border border-red-200 bg-red-50 px-4 py-3 text-xs leading-relaxed text-red-800">
              Can't reach the backend on port 8000. In the{' '}
              <code className="font-mono">backend</code> folder run{' '}
              <code className="font-mono">
                python manage.py runserver 8000 --settings=config.settings.local
              </code>{' '}
              (or <code className="font-mono">docker compose up -d</code>), then reload.
            </div>
          )}

          {signIn.error && !offline && (
            <div className="mt-6 whitespace-pre-line border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
              {signIn.error.message}
            </div>
          )}

          <Button
            variant="ghost"
            className="mt-6 w-full justify-center py-3.5"
            disabled
            title="Needs a Google client id from the backend owner"
          >
            <GoogleMark /> Continue with Google
          </Button>
          <p className="mt-2 text-center text-[11px] text-ink-soft">
            Disabled locally — needs the backend's Google client id.
          </p>

          <div className="my-7 flex items-center gap-4">
            <span className="h-px flex-1 bg-line" />
            <span className="font-display text-[10px] uppercase tracking-[0.16em] text-ink-soft">
              Demo accounts
            </span>
            <span className="h-px flex-1 bg-line" />
          </div>

          <div className="flex flex-col gap-2">
            {DEMO_USERS.map((user) => (
              <button
                key={user.email}
                onClick={() => {
                  setEmail(user.email)
                  go(user.email)
                }}
                disabled={signIn.pending}
                className={cn(
                  'group flex items-center justify-between gap-3 border border-line bg-white px-4 py-3 text-left',
                  'transition-[border-color,transform] duration-200 hover:border-ink disabled:opacity-50',
                  email === user.email && signIn.pending && 'border-ink'
                )}
              >
                <span className="min-w-0">
                  <span className="flex items-center gap-2">
                    <span className="text-sm font-medium text-ink">{user.name}</span>
                    <span
                      className={cn(
                        'rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide',
                        user.role === 'Client'
                          ? 'bg-business-dim text-business-ink'
                          : 'bg-student-dim text-student'
                      )}
                    >
                      {user.role}
                    </span>
                  </span>
                  <span className="mt-0.5 block truncate text-xs text-ink-soft">{user.blurb}</span>
                </span>
                {signIn.pending && email === user.email ? (
                  <Loader2 size={15} className="shrink-0 animate-spin text-ink-soft" />
                ) : (
                  <ArrowRight
                    size={15}
                    className="shrink-0 text-ink-soft transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-ink"
                  />
                )}
              </button>
            ))}
          </div>

          <button
            onClick={() => setCustom((open) => !open)}
            className="mt-5 text-xs text-ink-soft underline-offset-4 hover:text-ink hover:underline"
          >
            {custom ? 'Hide' : 'Use another seeded email'}
          </button>

          {custom && (
            <div className="mt-3 flex gap-2">
              <input
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                onKeyDown={(event) => event.key === 'Enter' && go(email)}
                placeholder="someone@demo.fmc.local"
                className={inputClass}
              />
              <Button onClick={() => go(email)} loading={signIn.pending}>
                Sign in
              </Button>
            </div>
          )}

          <Label className="mt-10">Note</Label>
          <p className="mt-2 text-[11px] leading-relaxed text-ink-soft">
            Dev sign-in only exists while the backend runs with{' '}
            <code className="font-mono">ENABLE_DEV_ENDPOINTS=true</code>. It is not available in
            production.
          </p>
        </div>
      </div>
    </div>
  )
}

function GoogleMark() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden>
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.76h3.57c2.08-1.92 3.28-4.74 3.28-8.09Z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.76c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84A11 11 0 0 0 12 23Z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.11a6.6 6.6 0 0 1 0-4.22V7.05H2.18a11 11 0 0 0 0 9.9l3.66-2.84Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 1.46 14.97.5 12 .5A11 11 0 0 0 2.18 7.05l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53Z"
      />
    </svg>
  )
}
