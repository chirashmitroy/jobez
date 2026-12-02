import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Check, ExternalLink, ShieldCheck } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import type { ConsentPurpose, Session } from '../api/types'
import { useAction } from '../api/hooks'
import { useSession } from '../state/session'
import { Button, Label } from '../ui/primitives'

/**
 * The privacy notice gate.
 *
 * Required by Indian data-protection law and enforced by the backend: until
 * this is accepted every other endpoint answers 403. ACCOUNT and MARKETPLACE
 * are not optional — the product cannot run without them — so they are shown
 * ticked and locked rather than pretending they are a choice.
 *
 * Answering "no" to the 18+ box deactivates the account, so it is a deliberate
 * action with its own confirmation rather than a checkbox you can skim past.
 */

const PURPOSES: {
  key: ConsentPurpose
  title: string
  body: string
  required: boolean
}[] = [
  {
    key: 'ACCOUNT',
    title: 'Your account',
    body: 'Sign-in, your profile, security and billing.',
    required: true,
  },
  {
    key: 'MARKETPLACE',
    title: 'The marketplace',
    body: 'Showing your profile to clients, ranking you for projects, and chat.',
    required: true,
  },
  {
    key: 'LOCATION',
    title: 'Location',
    body: 'Work areas and finding projects near you.',
    required: false,
  },
  {
    key: 'VERIFICATION',
    title: 'Verification',
    body: 'KYC, DigiLocker, credential checks and skill tests.',
    required: false,
  },
  {
    key: 'ANALYTICS',
    title: 'Product analytics',
    body: 'Understanding how the product is used so it can be improved.',
    required: false,
  },
  {
    key: 'MARKETING',
    title: 'Announcements',
    body: 'Occasional product news. Never sold on.',
    required: false,
  },
]

export default function Consent() {
  const { session, setSession, refresh } = useSession()
  const navigate = useNavigate()
  const notice = session?.notice

  const [age, setAge] = useState(false)
  const [chosen, setChosen] = useState<Set<ConsentPurpose>>(
    new Set(['ACCOUNT', 'MARKETPLACE', 'LOCATION'])
  )

  const accept = useAction(async () => {
    await api('/api/auth/consent/', {
      method: 'POST',
      body: {
        notice_version: notice?.version,
        age_confirmed: true,
        purposes: Array.from(chosen),
      },
    })
    const next = await api<Session>('/api/auth/me/')
    setSession(next)
    return next
  })

  const toggle = (key: ConsentPurpose, required: boolean) => {
    if (required) return
    setChosen((previous) => {
      const next = new Set(previous)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  return (
    <div className="jz-app flex min-h-screen items-center justify-center bg-paper px-6 py-12">
      <div className="w-full max-w-2xl">
        <div className="mb-8 flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center bg-ink text-paper">
            <ShieldCheck size={18} />
          </span>
          <div>
            <Label>Before you start</Label>
            <h1 className="font-display text-2xl font-semibold uppercase tracking-tight text-ink">
              Your privacy
            </h1>
          </div>
        </div>

        <div className="border border-line bg-white p-7">
          <p className="text-sm leading-relaxed text-ink-soft">
            {notice?.summary ?? 'How JobEz collects and uses your personal data.'}
          </p>
          {notice?.url && (
            <a
              href={notice.url}
              target="_blank"
              rel="noreferrer"
              className="mt-3 inline-flex items-center gap-1.5 text-xs text-student underline-offset-4 hover:underline"
            >
              Read the full notice <ExternalLink size={12} />
            </a>
          )}

          <div className="mt-7 flex flex-col gap-2 border-t border-line pt-7">
            {PURPOSES.map((purpose) => {
              const on = purpose.required || chosen.has(purpose.key)
              return (
                <button
                  key={purpose.key}
                  type="button"
                  onClick={() => toggle(purpose.key, purpose.required)}
                  disabled={purpose.required}
                  className={cn(
                    'flex items-start gap-3 border p-4 text-left transition-colors duration-200',
                    on ? 'border-ink bg-paper-dim/50' : 'border-line bg-white hover:border-ink-soft',
                    purpose.required && 'cursor-default opacity-90'
                  )}
                >
                  <span
                    className={cn(
                      'mt-0.5 flex h-4.5 w-4.5 shrink-0 items-center justify-center border transition-colors',
                      on ? 'border-ink bg-ink text-paper' : 'border-line bg-white'
                    )}
                    style={{ width: 18, height: 18 }}
                  >
                    {on && <Check size={12} strokeWidth={3} />}
                  </span>
                  <span className="min-w-0">
                    <span className="flex items-center gap-2">
                      <span className="text-sm font-medium text-ink">{purpose.title}</span>
                      {purpose.required && (
                        <span className="rounded bg-paper-dim px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-ink-soft">
                          Required
                        </span>
                      )}
                    </span>
                    <span className="mt-0.5 block text-xs leading-relaxed text-ink-soft">
                      {purpose.body}
                    </span>
                  </span>
                </button>
              )
            })}
          </div>

          <label className="mt-7 flex cursor-pointer items-start gap-3 border-t border-line pt-7">
            <input
              type="checkbox"
              checked={age}
              onChange={(event) => setAge(event.target.checked)}
              className="mt-0.5 h-[18px] w-[18px] shrink-0 accent-[#111111]"
            />
            <span className="text-sm text-ink">
              I confirm I am 18 or older.
              <span className="mt-0.5 block text-xs text-ink-soft">
                JobEz is for adults only. Saying no here closes the account.
              </span>
            </span>
          </label>

          {accept.error && (
            <p className="mt-5 whitespace-pre-line border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
              {accept.error.message}
            </p>
          )}

          <div className="mt-7 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-6">
            <button
              onClick={() => {
                refresh()
                navigate('/app/login')
              }}
              className="text-xs text-ink-soft underline-offset-4 hover:text-ink hover:underline"
            >
              Not now — sign out
            </button>
            <Button
              size="lg"
              disabled={!age}
              loading={accept.pending}
              onClick={() => accept.run().catch(() => {})}
            >
              Agree and continue
            </Button>
          </div>
        </div>
      </div>
    </div>
  )
}
