import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertTriangle, ArrowRight, Clock, MapPin, Users, Wallet, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import type { Application, NumberedPage, Project } from '../api/types'
import { useAction, useResource } from '../api/hooks'
import { useSession } from '../state/session'
import {
  Button,
  Field,
  Label,
  Skeleton,
  StatusBadge,
  formatDate,
  inputClass,
  money,
  relativeDate,
} from '../ui/primitives'
import { useToast } from '../state/toast'

/**
 * Project detail.
 *
 * A modal over the feed on desktop, full screen on mobile — but driven by the
 * URL (/app/project/:id), so it is linkable and the browser back button closes
 * it. Apply is a two-step: the form opens in place rather than on another
 * screen, because the only thing it collects is a note, a quote and a timeline.
 */
export default function ProjectDetail({
  projectId,
  onClose,
  onApplied,
}: {
  projectId: number
  onClose: () => void
  onApplied?: () => void
}) {
  const project = useResource<Project>(`/api/projects/${projectId}/`)
  const mine = useResource<NumberedPage<Application>>('/api/applications/')
  const { session } = useSession()
  const navigate = useNavigate()
  const toast = useToast()

  const [applying, setApplying] = useState(false)
  const [note, setNote] = useState('')
  const [quote, setQuote] = useState('')
  const [days, setDays] = useState('')

  // Escape closes, and the page behind must not scroll while this is open.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && onClose()
    document.addEventListener('keydown', onKey)
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = previous
    }
  }, [onClose])

  const existing = (mine.data?.results ?? []).find((a) => a.project === projectId)
  const isOwner = project.data?.owner.id === session?.profile.id

  const apply = useAction(async () => {
    const body: Record<string, unknown> = { cover_note: note.trim() }
    if (quote.trim()) body.quoted_amount = quote.trim()
    if (days.trim()) body.timeline_days = Number(days)
    const created = await api<Application>(`/api/projects/${projectId}/apply/`, {
      method: 'POST',
      body,
    })
    toast('Application sent', 'success')
    onApplied?.()
    onClose()
    navigate('/app/applied')
    return created
  })

  // On-site projects need a work area; the backend says so and we can act on it.
  const needsWorkArea = /work area/i.test(apply.error?.message ?? '')

  const pass = useAction(async () => {
    await api(`/api/projects/${projectId}/pass/`, { method: 'POST' })
    toast('Hidden from your feed', 'info')
    onApplied?.()
    onClose()
  })

  const data = project.data

  return (
    <div className="fixed inset-0 z-[150] flex items-start justify-center overflow-y-auto bg-ink/45 backdrop-blur-sm md:p-8">
      <div className="absolute inset-0" onClick={onClose} aria-hidden />

      <div
        role="dialog"
        aria-modal="true"
        className="relative z-10 flex min-h-screen w-full max-w-3xl flex-col border-line bg-white md:min-h-0 md:border"
        style={{ animation: 'jz-modal 320ms cubic-bezier(0.22,1,0.36,1)' }}
      >
        {project.loading && project.initial ? (
          <div className="p-8">
            <Skeleton className="mb-3 h-4 w-32" />
            <Skeleton className="mb-6 h-9 w-2/3" />
            <Skeleton className="mb-3 h-24 w-full" />
            <Skeleton className="h-24 w-full" />
          </div>
        ) : project.error ? (
          <div className="p-8">
            <p className="font-display text-lg font-semibold uppercase text-ink">
              {project.error.status === 404 ? 'Project not found' : 'Could not load this project'}
            </p>
            <p className="mt-2 text-sm text-ink-soft">{project.error.message}</p>
            <Button variant="ghost" className="mt-5" onClick={onClose}>
              Close
            </Button>
          </div>
        ) : data ? (
          <>
            <header className="flex items-start justify-between gap-4 border-b border-line px-6 py-5 md:px-8">
              <div className="min-w-0">
                <Label className="mb-2">
                  {data.project_type} · {data.industry}
                </Label>
                <h2 className="font-display text-2xl font-semibold leading-tight tracking-tight text-ink md:text-3xl">
                  {data.title}
                </h2>
                <p className="mt-1.5 text-sm text-ink-soft">
                  Posted by{' '}
                  <Link
                    to={`/app/profile/${data.owner.id}`}
                    onClick={onClose}
                    className="text-ink underline-offset-4 hover:underline"
                  >
                    {data.owner.name}
                  </Link>{' '}
                  · {relativeDate(data.created_at)}
                </p>
              </div>
              <button
                onClick={onClose}
                aria-label="Close"
                className="shrink-0 p-1 text-ink-soft transition-colors hover:text-ink"
              >
                <X size={20} />
              </button>
            </header>

            <div className="flex-1 overflow-y-auto px-6 py-6 md:max-h-[64vh] md:px-8">
              {data.under_review && (
                <div className="mb-6 flex items-start gap-2.5 border border-business bg-business-dim px-4 py-3">
                  <AlertTriangle size={15} className="mt-0.5 shrink-0 text-business-ink" />
                  <p className="text-xs leading-relaxed text-ink">
                    This project is being reviewed by our team. Only you can see it until that
                    finishes.
                  </p>
                </div>
              )}

              <div className="mb-7 grid gap-3 sm:grid-cols-3">
                <Stat icon={<Wallet size={13} />} label="Payment" value={money(data.payment_amount)} />
                <Stat
                  icon={<Clock size={13} />}
                  label="Deadline"
                  value={data.deadline ? formatDate(data.deadline) : 'Flexible'}
                />
                <Stat
                  icon={<MapPin size={13} />}
                  label={data.work_mode === 'REMOTE' ? 'Work mode' : 'Location'}
                  value={
                    data.work_mode === 'REMOTE'
                      ? 'Remote'
                      : data.location_name || data.work_mode.toLowerCase()
                  }
                />
              </div>

              <Section title="What's needed">{data.description}</Section>

              {data.requirements.length > 0 && (
                <div className="mb-7">
                  <Label className="mb-2">Skills</Label>
                  <div className="flex flex-wrap gap-1.5">
                    {data.requirements.map((requirement) => (
                      <span
                        key={requirement.skill_id}
                        className={cn(
                          'inline-flex items-center gap-1.5 border px-2.5 py-1 text-[11px] uppercase tracking-wide',
                          requirement.is_mandatory
                            ? 'border-ink bg-ink text-paper'
                            : 'border-line text-ink-soft'
                        )}
                      >
                        {requirement.skill_name}
                        {requirement.min_years && (
                          <span className="opacity-70">{Number(requirement.min_years)}y+</span>
                        )}
                      </span>
                    ))}
                  </div>
                  <p className="mt-2 text-[11px] text-ink-soft">
                    Filled chips are required. The rest count toward your match score.
                  </p>
                </div>
              )}

              {data.other_info && <Section title="Other information">{data.other_info}</Section>}

              <Section title="Payment terms">
                {data.payment_terms || 'Not specified.'}
                <span className="mt-3 block border border-line bg-business-dim px-3 py-2 text-xs text-ink">
                  Payment is made directly to the person doing the work. JobEz never holds project
                  money.
                </span>
              </Section>

              {data.terms_and_conditions && (
                <Section title="Terms and conditions">{data.terms_and_conditions}</Section>
              )}

              <div className="flex items-center gap-4 border-t border-line pt-5 text-xs text-ink-soft">
                <span className="flex items-center gap-1.5">
                  <Users size={13} /> {data.applicant_count}{' '}
                  {data.applicant_count === 1 ? 'applicant' : 'applicants'}
                </span>
                {data.distance_rule === 'STRICT' && (
                  <span>Within {Number(data.max_distance_km)} km only</span>
                )}
              </div>

              {applying && !isOwner && !existing && (
                <div className="mt-7 border border-line bg-paper-dim/60 p-5">
                  <Label className="mb-3">Your proposal</Label>
                  <div className="flex flex-col gap-4">
                    <Field
                      label="Cover note"
                      hint="Why you're a fit. Asking to be paid outside JobEz gets an application refused."
                      error={apply.fieldErrors.cover_note}
                    >
                      <textarea
                        value={note}
                        onChange={(event) => setNote(event.target.value)}
                        rows={4}
                        autoFocus
                        placeholder="I've done 40+ fit-outs of this size. I can start Monday."
                        className={cn(inputClass, 'resize-none')}
                      />
                    </Field>
                    <div className="grid gap-4 sm:grid-cols-2">
                      <Field
                        label="Your quote (₹)"
                        hint="Optional. Leave blank to accept the listed amount."
                        error={apply.fieldErrors.quoted_amount}
                      >
                        <input
                          value={quote}
                          onChange={(event) => setQuote(event.target.value.replace(/[^\d.]/g, ''))}
                          placeholder={String(Number(data.payment_amount))}
                          inputMode="decimal"
                          className={inputClass}
                        />
                      </Field>
                      <Field
                        label="Timeline (days)"
                        hint="Optional."
                        error={apply.fieldErrors.timeline_days}
                      >
                        <input
                          value={days}
                          onChange={(event) => setDays(event.target.value.replace(/\D/g, ''))}
                          placeholder="14"
                          inputMode="numeric"
                          className={inputClass}
                        />
                      </Field>
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Errors live above the footer, never inside the scroll area —
                a refusal you have to scroll to find reads as nothing happening. */}
            {apply.error && Object.keys(apply.fieldErrors).length === 0 && (
              <div className="border-t border-red-200 bg-red-50 px-6 py-3 md:px-8">
                <p className="whitespace-pre-line text-xs leading-relaxed text-red-800">
                  {apply.error.message}
                </p>
                {needsWorkArea && (
                  <button
                    onClick={() => {
                      onClose()
                      navigate('/app/profile')
                    }}
                    className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-red-900 underline underline-offset-4"
                  >
                    Add a work area on your profile <ArrowRight size={12} />
                  </button>
                )}
              </div>
            )}

            <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-6 py-5 md:px-8">
              <div className="flex items-center gap-2 text-xs text-ink-soft">
                {isOwner ? (
                  <span>This is your project.</span>
                ) : existing ? (
                  <>
                    <span>Your application is</span>
                    <StatusBadge status={existing.status} />
                  </>
                ) : (
                  <button
                    onClick={() => pass.run().catch(() => {})}
                    disabled={pass.pending}
                    className="underline-offset-4 transition-colors hover:text-ink hover:underline disabled:opacity-50"
                  >
                    Not interested
                  </button>
                )}
              </div>

              {isOwner ? (
                <Button
                  onClick={() => {
                    onClose()
                    navigate(`/app/posted/${data.id}`)
                  }}
                >
                  View applicants ({data.applicant_count})
                </Button>
              ) : existing ? (
                <Button variant="ghost" disabled>
                  Applied {relativeDate(existing.created_at)}
                </Button>
              ) : applying ? (
                <div className="flex gap-2">
                  <Button variant="ghost" onClick={() => setApplying(false)}>
                    Cancel
                  </Button>
                  <Button
                    variant="blue"
                    loading={apply.pending}
                    disabled={!note.trim()}
                    onClick={() => apply.run().catch(() => {})}
                  >
                    Send application
                  </Button>
                </div>
              ) : (
                <Button variant="blue" size="lg" onClick={() => setApplying(true)}>
                  Apply
                </Button>
              )}
            </footer>
          </>
        ) : null}
      </div>
    </div>
  )
}

function Stat({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode
  label: string
  value: string
}) {
  return (
    <div className="border border-line bg-paper-dim/60 p-4">
      <Label className="mb-1.5 flex items-center gap-1.5">
        {icon} {label}
      </Label>
      <p className="font-display text-base font-semibold capitalize text-ink">{value}</p>
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mb-7">
      <Label className="mb-2">{title}</Label>
      <div className="whitespace-pre-line text-sm leading-relaxed text-ink-soft">{children}</div>
    </div>
  )
}
