import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Check,
  MessageSquare,
  RefreshCw,
  Sparkles,
  TrendingUp,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import {
  APPLICANTS_PAGE_SIZE,
  type ApplicantsPage,
  type ApplicationStatus,
  type Project,
  type RankedApplicant,
  type ScoreBreakdown,
} from '../api/types'
import { useAction, useResource } from '../api/hooks'
import {
  Avatar,
  Button,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Label,
  Skeleton,
  StatusBadge,
  money,
} from '../ui/primitives'
import { useToast } from '../state/toast'

/**
 * Ranked applicants — the heart of the product.
 *
 * The server does the ranking and the order it returns IS the answer, so this
 * screen never sorts. What it adds is legibility: the score as a percentage,
 * the server's own `reasons` as chips, and a "Why?" panel that opens the full
 * six-component breakdown.
 *
 * Some reasons are warnings rather than praise ("Quote far below budget",
 * "Currently busy"). The backend hands them over in the same list, so we style
 * them apart rather than letting a red flag read like a credential.
 */

const WARNING_WORDS = ['below', 'busy', 'far', 'penalty', 'beyond', 'missing', 'no ']

function isWarning(reason: string) {
  const lower = reason.toLowerCase()
  return WARNING_WORDS.some((word) => lower.includes(word))
}

type Tab = 'ranked' | 'not_eligible' | 'scoring'

export default function Applicants() {
  const { projectId } = useParams()
  const id = Number(projectId)
  const navigate = useNavigate()
  const toast = useToast()

  const [tab, setTab] = useState<Tab>('ranked')
  const [page, setPage] = useState(1)
  const [openScore, setOpenScore] = useState<number | null>(null)
  const [toReject, setToReject] = useState<RankedApplicant | null>(null)

  const project = useResource<Project>(`/api/projects/${id}/`)
  const query =
    tab === 'ranked'
      ? `/api/projects/${id}/applicants/${page > 1 ? `?page=${page}` : ''}`
      : `/api/projects/${id}/applicants/?tab=${tab}`
  const applicants = useResource<ApplicantsPage>(query)

  const setStatus = useAction(async (applicationId: number, status: ApplicationStatus) => {
    await api(`/api/applications/${applicationId}/`, { method: 'PATCH', body: { status } })
    // The PATCH answers with {id, status} only, so patch the row in place
    // rather than pretending the response is a whole applicant.
    applicants.setData((previous) =>
      previous
        ? {
            ...previous,
            results: previous.results.map((row) =>
              row.application_id === applicationId ? { ...row, status } : row
            ),
          }
        : previous!
    )
    toast(
      status === 'ACCEPTED'
        ? 'Hired — they have been notified'
        : status === 'SHORTLISTED'
          ? 'Shortlisted'
          : 'Rejected',
      status === 'REJECTED' ? 'info' : 'success'
    )
  })

  const openChat = useAction(async (row: RankedApplicant) => {
    if (row.conversation_id) {
      navigate(`/app/chats/${row.conversation_id}`)
      return
    }
    const result = await api<{ conversation_id: number }>(
      `/api/applications/${row.application_id}/chat/`,
      { method: 'POST' }
    )
    navigate(`/app/chats/${result.conversation_id}`)
  })

  const rescore = useAction(async () => {
    await api(`/api/projects/${id}/rescore/`, { method: 'POST' })
    toast('Rescoring — refresh in a moment', 'info')
  })

  const rows = applicants.data?.results ?? []
  const hasMore = tab === 'ranked' && rows.length === APPLICANTS_PAGE_SIZE

  return (
    <>
      <Link
        to="/app/posted"
        className="mb-6 inline-flex items-center gap-2 text-[13px] text-ink-soft transition-colors hover:text-ink"
      >
        <ArrowLeft size={15} /> Your projects
      </Link>

      <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <Label className="mb-2">
            {project.data ? `${project.data.applicant_count} applicants` : 'Applicants'}
          </Label>
          <h1 className="font-display text-3xl font-semibold uppercase leading-[0.98] tracking-tight text-ink md:text-4xl">
            {project.data?.title ?? <Skeleton className="h-9 w-64" />}
          </h1>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-ink-soft">
            Ranked best match first by skills, reputation, distance, verification and the proposal
            itself. This order is the system's answer — it is not sorted again here.
          </p>
        </div>
        <Button variant="ghost" onClick={() => rescore.run().catch(() => {})} loading={rescore.pending}>
          <RefreshCw size={14} /> Recalculate
        </Button>
      </div>

      <div className="mb-6 flex flex-wrap gap-1 border-b border-line">
        {(
          [
            { key: 'ranked', label: 'Ranked' },
            { key: 'not_eligible', label: 'Not eligible' },
            { key: 'scoring', label: 'Being scored' },
          ] as const
        ).map((item) => (
          <button
            key={item.key}
            onClick={() => {
              setTab(item.key)
              setPage(1)
            }}
            className={cn(
              '-mb-px border-b-2 px-4 py-2.5 text-[13px] font-medium transition-colors duration-200',
              tab === item.key
                ? 'border-ink text-ink'
                : 'border-transparent text-ink-soft hover:text-ink'
            )}
          >
            {item.label}
          </button>
        ))}
      </div>

      {applicants.loading && applicants.initial ? (
        <div className="flex flex-col gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-48" />
          ))}
        </div>
      ) : applicants.error ? (
        <ErrorState message={applicants.error.message} onRetry={applicants.refetch} />
      ) : rows.length === 0 ? (
        <EmptyState
          title={
            tab === 'not_eligible'
              ? 'Everyone who applied is eligible'
              : tab === 'scoring'
                ? 'Nothing is being scored'
                : 'No applicants yet'
          }
          body={
            tab === 'not_eligible'
              ? 'People who fail a hard rule — too far away, missing a required skill — would show here.'
              : tab === 'scoring'
                ? 'Brand new applications appear here for a few seconds while they are scored.'
                : 'Applications will appear here, best match first.'
          }
        />
      ) : (
        <div className="flex flex-col gap-4">
          {rows.map((row, index) => (
            <ApplicantCard
              key={row.application_id}
              row={row}
              rank={tab === 'ranked' ? (page - 1) * APPLICANTS_PAGE_SIZE + index + 1 : undefined}
              index={index}
              projectId={id}
              budget={project.data?.payment_amount}
              scoreOpen={openScore === row.application_id}
              onToggleScore={() =>
                setOpenScore((current) => (current === row.application_id ? null : row.application_id))
              }
              onStatus={(status) => setStatus.run(row.application_id, status).catch(() => {})}
              onReject={() => setToReject(row)}
              onChat={() => openChat.run(row).catch(() => {})}
              busy={setStatus.pending || openChat.pending}
            />
          ))}
        </div>
      )}

      {hasMore && (
        <div className="mt-8 flex items-center justify-center gap-3">
          <Button variant="ghost" disabled={page === 1} onClick={() => setPage((p) => p - 1)}>
            Previous
          </Button>
          <span className="font-display text-xs uppercase tracking-wide text-ink-soft">
            Page {page}
          </span>
          <Button variant="ghost" onClick={() => setPage((p) => p + 1)}>
            Next
          </Button>
        </div>
      )}
      {!hasMore && page > 1 && (
        <div className="mt-8 flex justify-center">
          <Button variant="ghost" onClick={() => setPage((p) => p - 1)}>
            Previous page
          </Button>
        </div>
      )}

      <ConfirmDialog
        open={!!toReject}
        title="Reject this applicant?"
        body={`${toReject?.applicant.name ?? 'They'} will see the status change on their Applied page. This cannot be undone.`}
        confirmLabel="Reject"
        pending={setStatus.pending}
        onCancel={() => setToReject(null)}
        onConfirm={async () => {
          if (toReject) {
            await setStatus.run(toReject.application_id, 'REJECTED').catch(() => {})
          }
          setToReject(null)
        }}
      />
    </>
  )
}

function ApplicantCard({
  row,
  rank,
  index,
  projectId,
  budget,
  scoreOpen,
  onToggleScore,
  onStatus,
  onReject,
  onChat,
  busy,
}: {
  row: RankedApplicant
  rank?: number
  index: number
  projectId: number
  budget?: string
  scoreOpen: boolean
  onToggleScore: () => void
  onStatus: (status: ApplicationStatus) => void
  onReject: () => void
  onChat: () => void
  busy: boolean
}) {
  const navigate = useNavigate()
  const score = Math.round(row.final_score)

  return (
    <div
      className={cn(
        'border bg-white transition-[border-color,box-shadow] duration-300',
        row.status === 'ACCEPTED'
          ? 'border-student shadow-[0_0_0_1px_var(--color-student)]'
          : row.is_rising
            ? 'border-business'
            : 'border-line hover:border-ink-soft',
        !row.eligible && 'opacity-80'
      )}
      style={{ animation: `jz-rise 420ms cubic-bezier(0.22,1,0.36,1) ${Math.min(index, 8) * 50}ms both` }}
    >
      <div className="flex flex-col gap-5 p-5 md:flex-row md:p-6">
        {/* Score dial */}
        {row.eligible && !row.scoring && (
          <div className="flex shrink-0 flex-row items-center gap-4 md:flex-col md:gap-2">
            <ScoreDial value={score} />
            {rank !== undefined && (
              <span className="font-display text-[10px] uppercase tracking-[0.14em] text-ink-soft">
                Rank {rank}
              </span>
            )}
          </div>
        )}

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <button
              onClick={() => navigate(`/app/profile/${row.applicant.id}`)}
              className="group flex min-w-0 items-center gap-3 text-left"
            >
              <Avatar name={row.applicant.name} url={row.applicant.avatar_url} size={44} />
              <span className="min-w-0">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-display text-lg font-semibold tracking-tight text-ink underline-offset-4 group-hover:underline">
                    {row.applicant.name}
                  </span>
                  {row.is_rising && (
                    <span className="inline-flex items-center gap-1 rounded bg-business px-2 py-0.5 font-display text-[9px] font-semibold uppercase tracking-wide text-ink">
                      <TrendingUp size={10} /> Rising talent
                    </span>
                  )}
                </span>
                <span className="mt-0.5 block text-xs text-ink-soft">
                  {row.applicant.work_mode === 'REMOTE'
                    ? 'Works remotely'
                    : row.applicant.work_mode === 'ONSITE'
                      ? 'On site'
                      : 'On site or remote'}
                  {row.distance_km !== null && ` · ${row.distance_km.toFixed(1)} km away`}
                </span>
              </span>
            </button>

            <StatusBadge status={row.status} />
          </div>

          {row.is_rising && (
            <p className="mt-3 flex items-start gap-2 border border-business bg-business-dim px-3 py-2 text-[11px] leading-relaxed text-ink">
              <Sparkles size={12} className="mt-0.5 shrink-0 text-business-ink" />
              A promising newcomer the system deliberately gives a fair shot on page one. Fewer
              completed projects, not less ability.
            </p>
          )}

          {!row.eligible && row.ineligible_reason && (
            <p className="mt-3 border border-line bg-paper-dim px-3 py-2 text-xs text-ink-soft">
              Not eligible — {row.ineligible_reason.toLowerCase()}
            </p>
          )}

          {row.scoring && (
            <p className="mt-3 flex items-center gap-2 text-xs text-ink-soft">
              <RefreshCw size={12} className="animate-spin" /> Being scored…
            </p>
          )}

          {/* The server's own reasons */}
          {row.reasons.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {row.reasons.map((reason) => (
                <span
                  key={reason}
                  className={cn(
                    'border px-2 py-1 text-[10px] uppercase tracking-wide',
                    isWarning(reason)
                      ? 'border-business bg-business-dim text-business-ink'
                      : 'border-line text-ink-soft'
                  )}
                >
                  {reason}
                </span>
              ))}
            </div>
          )}

          {row.proposal.cover_note && (
            <p className="mt-4 border-l-2 border-line pl-3 text-sm leading-relaxed text-ink-soft">
              {row.proposal.cover_note}
            </p>
          )}

          <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-ink-soft">
            {row.proposal.quoted_amount && (
              <span>
                Quote{' '}
                <span className="font-display font-semibold text-ink">
                  {money(row.proposal.quoted_amount)}
                </span>
                {budget && Number(row.proposal.quoted_amount) < Number(budget) && (
                  <span className="ml-1 text-student">
                    ({Math.round((1 - Number(row.proposal.quoted_amount) / Number(budget)) * 100)}%
                    under budget)
                  </span>
                )}
              </span>
            )}
            {row.proposal.timeline_days && <span>{row.proposal.timeline_days} days</span>}
            {row.eligible && !row.scoring && (
              <button
                onClick={onToggleScore}
                className="font-medium text-student underline-offset-4 hover:underline"
              >
                {scoreOpen ? 'Hide breakdown' : 'Why this rank?'}
              </button>
            )}
          </div>
        </div>
      </div>

      {scoreOpen && <ScorePanel projectId={projectId} applicationId={row.application_id} />}

      <div className="flex flex-wrap gap-2 border-t border-line px-5 py-4 md:px-6">
        <Button
          variant="blue"
          size="sm"
          disabled={busy || row.status === 'ACCEPTED'}
          onClick={() => onStatus('ACCEPTED')}
        >
          <Check size={14} /> {row.status === 'ACCEPTED' ? 'Hired' : 'Hire'}
        </Button>
        <Button
          variant="yellow"
          size="sm"
          disabled={busy || row.status === 'SHORTLISTED' || row.status === 'ACCEPTED'}
          onClick={() => onStatus('SHORTLISTED')}
        >
          Shortlist
        </Button>
        <Button variant="ghost" size="sm" disabled={busy || row.status === 'REJECTED'} onClick={onReject}>
          <X size={14} /> Reject
        </Button>
        <Button variant="ghost" size="sm" disabled={busy} onClick={onChat} className="ml-auto">
          <MessageSquare size={14} /> {row.conversation_id ? 'Open chat' : 'Start chat'}
        </Button>
      </div>
    </div>
  )
}

function ScoreDial({ value }: { value: number }) {
  const radius = 26
  const circumference = 2 * Math.PI * radius
  const offset = circumference * (1 - value / 100)
  const tone = value >= 80 ? 'var(--color-student)' : value >= 60 ? '#B8901C' : '#8A8780'

  return (
    <div className="relative h-16 w-16 shrink-0">
      <svg viewBox="0 0 64 64" className="h-16 w-16 -rotate-90">
        <circle cx="32" cy="32" r={radius} fill="none" stroke="var(--color-line)" strokeWidth="4" />
        <circle
          cx="32"
          cy="32"
          r={radius}
          fill="none"
          stroke={tone}
          strokeWidth="4"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          style={{ transition: 'stroke-dashoffset 900ms cubic-bezier(0.22,1,0.36,1)' }}
        />
      </svg>
      <span className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-base font-semibold leading-none text-ink">{value}</span>
        <span className="font-display text-[8px] uppercase tracking-wide text-ink-soft">match</span>
      </span>
    </div>
  )
}

const COMPONENTS: { key: keyof ScoreBreakdown; label: string; help: string }[] = [
  { key: 'fit', label: 'Skill fit', help: 'How well their skills cover what you asked for' },
  { key: 'reputation', label: 'Reputation', help: 'Ratings and completed work on JobEz' },
  { key: 'proximity', label: 'Proximity', help: 'How close they are to the work' },
  { key: 'verification', label: 'Verification', help: 'KYC, credentials and assessed skills' },
  { key: 'proposal', label: 'Proposal', help: 'Quote and timeline against your budget' },
  { key: 'responsiveness', label: 'Responsiveness', help: 'How quickly they reply' },
]

function ScorePanel({ projectId, applicationId }: { projectId: number; applicationId: number }) {
  const score = useResource<ScoreBreakdown>(
    `/api/projects/${projectId}/applicants/${applicationId}/score/`
  )

  if (score.loading && score.initial) {
    return (
      <div className="border-t border-line bg-paper-dim/50 p-6">
        <Skeleton className="h-32 w-full" />
      </div>
    )
  }
  if (score.error) {
    return (
      <div className="border-t border-line bg-paper-dim/50 p-6 text-sm text-red-700">
        {score.error.message}
      </div>
    )
  }
  const data = score.data
  if (!data) return null

  return (
    <div
      className="border-t border-line bg-paper-dim/50 p-6"
      style={{ animation: 'jz-expand 320ms cubic-bezier(0.22,1,0.36,1)' }}
    >
      <Label className="mb-4">Score breakdown</Label>

      <div className="grid gap-x-8 gap-y-3 md:grid-cols-2">
        {COMPONENTS.map((component) => {
          const raw = data[component.key]
          const value = typeof raw === 'number' ? raw : 0
          return (
            <div key={component.key}>
              <div className="mb-1 flex items-baseline justify-between gap-2">
                <span className="text-xs font-medium text-ink" title={component.help}>
                  {component.label}
                </span>
                <span className="font-display text-xs tabular-nums text-ink-soft">
                  {(value * 100).toFixed(0)}%
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-line">
                <div
                  className="h-full rounded-full bg-ink"
                  style={{
                    width: `${Math.max(0, Math.min(1, value)) * 100}%`,
                    transition: 'width 700ms cubic-bezier(0.22,1,0.36,1)',
                  }}
                />
              </div>
              <p className="mt-1 text-[10px] leading-relaxed text-ink-soft">{component.help}</p>
            </div>
          )
        })}
      </div>

      <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-2 border-t border-line pt-4 text-xs">
        <span className="text-ink-soft">
          Bonus <span className="font-display font-semibold text-student">+{data.bonus.toFixed(2)}</span>
        </span>
        <span className="text-ink-soft">
          Penalty{' '}
          <span className={cn('font-display font-semibold', data.penalty > 0 ? 'text-red-700' : 'text-ink')}>
            −{data.penalty.toFixed(2)}
          </span>
        </span>
        <span className="text-ink-soft">
          Dampener{' '}
          <span
            className={cn('font-display font-semibold', data.dampener > 0 ? 'text-business-ink' : 'text-ink')}
          >
            −{data.dampener.toFixed(2)}
          </span>
        </span>
        <span className="ml-auto font-display font-semibold text-ink">
          Final {data.final_score.toFixed(2)}
        </span>
      </div>
    </div>
  )
}
