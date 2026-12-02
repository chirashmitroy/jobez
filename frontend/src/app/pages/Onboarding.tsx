import { useState } from 'react'
import { ArrowRight, Check, Phone, Plus, Sparkles, UserRound } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import type { MySkill, Session, Skill, WorkMode } from '../api/types'
import { useAction, useResource } from '../api/hooks'
import { useSession } from '../state/session'
import { Button, Field, Label, SkillChip, inputClass } from '../ui/primitives'
import { useToast } from '../state/toast'

/**
 * Onboarding.
 *
 * Three steps, but which one you land on is decided by the backend's own flags
 * (first_name missing → profile, phone_verified false → phone), not by a step
 * counter this screen keeps. Reloading mid-way therefore resumes in the right
 * place instead of starting over.
 *
 * Skills are optional but they drive the ranking, so the step says so rather
 * than leaving the user to guess why it is there.
 */

const WORK_MODES: { value: WorkMode; label: string; body: string }[] = [
  { value: 'ONSITE', label: 'On site', body: 'You travel to the work' },
  { value: 'REMOTE', label: 'Remote', body: 'You work from anywhere' },
  { value: 'BOTH', label: 'Both', body: 'Whatever the project needs' },
]

export default function Onboarding({ step }: { step: 'profile' | 'phone' }) {
  return step === 'profile' ? <ProfileStep /> : <PhoneStep />
}

function Shell({
  icon,
  eyebrow,
  title,
  children,
}: {
  icon: React.ReactNode
  eyebrow: string
  title: string
  children: React.ReactNode
}) {
  return (
    <div className="jz-app flex min-h-screen items-center justify-center bg-paper px-6 py-12">
      <div className="w-full max-w-xl">
        <div className="mb-8 flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center bg-ink text-paper">{icon}</span>
          <div>
            <Label>{eyebrow}</Label>
            <h1 className="font-display text-2xl font-semibold uppercase tracking-tight text-ink">
              {title}
            </h1>
          </div>
        </div>
        <div className="border border-line bg-white p-7">{children}</div>
      </div>
    </div>
  )
}

function ProfileStep() {
  const { session, setSession } = useSession()
  const profile = session?.profile
  const [first, setFirst] = useState(profile?.first_name ?? '')
  const [last, setLast] = useState(profile?.last_name ?? '')
  const [bio, setBio] = useState(profile?.bio ?? '')
  const [company, setCompany] = useState(profile?.company_name ?? '')
  const [mode, setMode] = useState<WorkMode>(profile?.work_mode ?? 'BOTH')

  const save = useAction(async () => {
    await api('/api/auth/me/', {
      method: 'PATCH',
      body: {
        first_name: first.trim(),
        last_name: last.trim(),
        bio: bio.trim(),
        company_name: company.trim(),
        work_mode: mode,
      },
    })
    const next = await api<Session>('/api/auth/me/')
    setSession(next)
    return next
  })

  return (
    <Shell icon={<UserRound size={18} />} eyebrow="Step 1 of 2" title="Who you are">
      <p className="mb-6 text-sm leading-relaxed text-ink-soft">
        This is what clients and workers see when your name comes up.
      </p>

      <div className="flex flex-col gap-5">
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="First name" required error={save.fieldErrors.first_name}>
            <input
              value={first}
              onChange={(event) => setFirst(event.target.value)}
              placeholder="Rahul"
              className={inputClass}
              autoFocus
            />
          </Field>
          <Field label="Last name" error={save.fieldErrors.last_name}>
            <input
              value={last}
              onChange={(event) => setLast(event.target.value)}
              placeholder="Sharma"
              className={inputClass}
            />
          </Field>
        </div>

        <Field
          label="About you"
          hint="One or two lines. What you do and what you are good at."
          error={save.fieldErrors.bio}
        >
          <textarea
            value={bio}
            onChange={(event) => setBio(event.target.value)}
            rows={3}
            placeholder="Carpenter with 8 years on retail fit-outs across Ahmedabad."
            className={cn(inputClass, 'resize-none')}
          />
        </Field>

        <Field label="Company" hint="Leave blank if you work on your own." error={save.fieldErrors.company_name}>
          <input
            value={company}
            onChange={(event) => setCompany(event.target.value)}
            placeholder="Sharma Interiors"
            className={inputClass}
          />
        </Field>

        <div>
          <Label className="mb-2">How you work</Label>
          <div className="grid gap-2 sm:grid-cols-3">
            {WORK_MODES.map((option) => (
              <button
                key={option.value}
                type="button"
                onClick={() => setMode(option.value)}
                className={cn(
                  'border p-3 text-left transition-colors duration-200',
                  mode === option.value
                    ? 'border-ink bg-paper-dim/60'
                    : 'border-line bg-white hover:border-ink-soft'
                )}
              >
                <span className="block text-sm font-medium text-ink">{option.label}</span>
                <span className="mt-0.5 block text-[11px] text-ink-soft">{option.body}</span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {save.error && Object.keys(save.fieldErrors).length === 0 && (
        <p className="mt-5 whitespace-pre-line border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
          {save.error.message}
        </p>
      )}

      <Button
        size="lg"
        className="mt-7 w-full"
        disabled={!first.trim()}
        loading={save.pending}
        onClick={() => save.run().catch(() => {})}
      >
        Continue <ArrowRight size={15} />
      </Button>
    </Shell>
  )
}

function PhoneStep() {
  const { setSession } = useSession()
  const toast = useToast()
  const [phone, setPhone] = useState('')
  const [otp, setOtp] = useState('')
  const [sent, setSent] = useState(false)

  const send = useAction(async () => {
    const result = await api<{ detail?: string }>('/api/me/phone/send-otp/', {
      method: 'POST',
      body: { phone: phone.trim() },
    })
    setSent(true)
    toast(result?.detail ?? 'Code sent.', 'success')
    return result
  })

  const verify = useAction(async () => {
    await api('/api/me/phone/verify/', {
      method: 'POST',
      body: { phone: phone.trim(), otp: otp.trim() },
    })
    const next = await api<Session>('/api/auth/me/')
    setSession(next)
    return next
  })

  return (
    <Shell icon={<Phone size={18} />} eyebrow="Step 2 of 2" title="Verify your phone">
      <p className="mb-6 text-sm leading-relaxed text-ink-soft">
        A verified number is how the other side knows someone real is behind the profile. It is never
        shown publicly.
      </p>

      <div className="flex flex-col gap-5">
        <Field
          label="Mobile number"
          hint="Indian mobile. 9876501234, +919876501234 and 09876501234 all work."
          error={send.fieldErrors.phone ?? verify.fieldErrors.phone}
        >
          <div className="flex gap-2">
            <input
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
              placeholder="9876501234"
              inputMode="tel"
              disabled={sent}
              className={inputClass}
            />
            <Button
              variant="ghost"
              onClick={() => send.run().catch(() => {})}
              loading={send.pending}
              disabled={phone.trim().length < 10}
            >
              {sent ? 'Resend' : 'Send code'}
            </Button>
          </div>
        </Field>

        {sent && (
          <Field
            label="6-digit code"
            hint="Check your messages."
            error={verify.fieldErrors.otp}
          >
            <input
              value={otp}
              onChange={(event) => setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))}
              onKeyDown={(event) => event.key === 'Enter' && verify.run().catch(() => {})}
              placeholder="000000"
              inputMode="numeric"
              autoFocus
              className={cn(inputClass, 'font-display text-lg tracking-[0.4em]')}
            />
          </Field>
        )}
      </div>

      {(send.error || verify.error) && (
        <p className="mt-5 whitespace-pre-line border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800">
          {(verify.error ?? send.error)?.message}
        </p>
      )}

      {sent && (
        <p className="mt-4 border border-line bg-paper-dim px-4 py-3 text-[11px] leading-relaxed text-ink-soft">
          Running locally? No SMS is actually sent — the backend's sandbox keeps an inbox at{' '}
          <a
            href="/sandbox/sms/"
            target="_blank"
            rel="noreferrer"
            className="text-student underline underline-offset-4"
          >
            /sandbox/sms/
          </a>
          . Your code is the newest message there.
        </p>
      )}

      <Button
        size="lg"
        className="mt-7 w-full"
        disabled={!sent || otp.length < 4}
        loading={verify.pending}
        onClick={() => verify.run().catch(() => {})}
      >
        Verify and continue <ArrowRight size={15} />
      </Button>
    </Shell>
  )
}

/**
 * Skills picker, shown inside Profile rather than as a gate — the backend does
 * not require skills to use the app, only to rank well.
 */
export function SkillPicker() {
  const toast = useToast()
  const all = useResource<Skill[]>('/api/skills/')
  const mine = useResource<MySkill[]>('/api/me/skills/')
  const [adding, setAdding] = useState(false)
  const [skillId, setSkillId] = useState('')
  const [years, setYears] = useState('')

  const add = useAction(async () => {
    const created = await api<MySkill>('/api/me/skills/', {
      method: 'POST',
      body: { skill: Number(skillId), years_experience: years || '0' },
    })
    mine.setData((previous) => [...(previous ?? []), created])
    setAdding(false)
    setSkillId('')
    setYears('')
    toast('Skill added', 'success')
    return created
  })

  const taken = new Set((mine.data ?? []).map((s) => s.skill))
  const available = (all.data ?? []).filter((s) => !taken.has(s.id))

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <Label>Your skills</Label>
        {!adding && available.length > 0 && (
          <Button variant="quiet" size="sm" onClick={() => setAdding(true)}>
            <Plus size={14} /> Add
          </Button>
        )}
      </div>

      {mine.data && mine.data.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {mine.data.map((skill) => (
            <SkillChip
              key={skill.id}
              name={skill.skill_name}
              level={skill.level}
              years={skill.years_experience}
            />
          ))}
        </div>
      ) : (
        <p className="text-sm text-ink-soft">
          No skills yet. Projects are matched on these, so adding a few changes how often you appear.
        </p>
      )}

      {adding && (
        <div className="mt-4 border border-line bg-paper-dim/50 p-4">
          <div className="flex flex-col gap-3 sm:flex-row">
            <select
              value={skillId}
              onChange={(event) => setSkillId(event.target.value)}
              className={inputClass}
            >
              <option value="">Pick a skill…</option>
              {available.map((skill) => (
                <option key={skill.id} value={skill.id}>
                  {skill.name} — {skill.category}
                </option>
              ))}
            </select>
            <input
              value={years}
              onChange={(event) => setYears(event.target.value)}
              placeholder="Years"
              inputMode="decimal"
              className={cn(inputClass, 'sm:w-28')}
            />
          </div>
          {add.error && <p className="mt-2 text-xs text-red-700">{add.error.message}</p>}
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setAdding(false)}>
              Cancel
            </Button>
            <Button
              size="sm"
              disabled={!skillId}
              loading={add.pending}
              onClick={() => add.run().catch(() => {})}
            >
              <Check size={14} /> Add skill
            </Button>
          </div>
        </div>
      )}

      <p className="mt-4 flex items-start gap-2 text-[11px] leading-relaxed text-ink-soft">
        <Sparkles size={13} className="mt-0.5 shrink-0 text-student" />
        Levels rise on their own: claimed, then document, then verified or assessed, then proven on
        JobEz. You cannot set them yourself.
      </p>
    </div>
  )
}
