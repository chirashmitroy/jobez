import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Clock, Wallet } from 'lucide-react'
import type { Application, ApplicationStatus, NumberedPage } from '../api/types'
import { useResource } from '../api/hooks'
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  Label,
  PageTitle,
  Skeleton,
  StatusBadge,
  Tabs,
  money,
  relativeDate,
} from '../ui/primitives'

/**
 * Applications I sent.
 *
 * The endpoint pages but does not filter by status, so the tabs filter the
 * page in the browser — and the counts say "on this page" rather than implying
 * they cover all 41.
 */
export default function Applied() {
  const navigate = useNavigate()
  const [tab, setTab] = useState<ApplicationStatus | 'ALL'>('ALL')
  const [page, setPage] = useState(1)

  const applications = useResource<NumberedPage<Application>>(
    `/api/applications/${page > 1 ? `?page=${page}` : ''}`
  )

  const rows = applications.data?.results ?? []
  const counts = useMemo(() => {
    const map: Record<string, number> = { ALL: rows.length }
    for (const row of rows) map[row.status] = (map[row.status] ?? 0) + 1
    return map
  }, [rows])

  const shown = tab === 'ALL' ? rows : rows.filter((row) => row.status === tab)

  return (
    <>
      <PageTitle
        eyebrow="Applied"
        title="Your applications"
        sub="Every project you've applied to, with where it stands. Clients are notified the moment a status changes."
      />

      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          { value: 'ALL', label: 'All', count: counts.ALL },
          { value: 'PENDING', label: 'Pending', count: counts.PENDING ?? 0 },
          { value: 'SHORTLISTED', label: 'Shortlisted', count: counts.SHORTLISTED ?? 0 },
          { value: 'ACCEPTED', label: 'Hired', count: counts.ACCEPTED ?? 0 },
          { value: 'REJECTED', label: 'Rejected', count: counts.REJECTED ?? 0 },
        ]}
      />

      {applications.loading && applications.initial ? (
        <div className="flex flex-col gap-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
      ) : applications.error ? (
        <ErrorState message={applications.error.message} onRetry={applications.refetch} />
      ) : shown.length === 0 ? (
        <EmptyState
          title={tab === 'ALL' ? 'Nothing yet' : `No ${tab.toLowerCase()} applications on this page`}
          body={
            tab === 'ALL'
              ? 'Projects you apply to show up here with their status.'
              : 'Try another tab, or the next page.'
          }
          action={tab === 'ALL' ? <Button onClick={() => navigate('/app')}>Find work</Button> : undefined}
        />
      ) : (
        <div className="flex flex-col gap-3">
          {shown.map((row, index) => (
            <Card
              key={row.id}
              interactive
              onClick={() => navigate(`/app/project/${row.project}`)}
              className="flex flex-wrap items-start justify-between gap-4 p-5"
              style={{
                animation: `jz-rise 420ms cubic-bezier(0.22,1,0.36,1) ${Math.min(index, 8) * 45}ms both`,
              }}
            >
              <div className="min-w-0 flex-1">
                <h3 className="font-display text-lg font-semibold tracking-tight text-ink">
                  {row.project_title}
                </h3>
                <p className="mt-0.5 text-xs text-ink-soft">
                  Applied {relativeDate(row.created_at)}
                  {row.outcome !== 'NONE' && ` · ${row.outcome.replace(/_/g, ' ').toLowerCase()}`}
                </p>
                {row.cover_note && (
                  <p className="mt-2 line-clamp-2 border-l-2 border-line pl-3 text-xs italic leading-relaxed text-ink-soft">
                    {row.cover_note}
                  </p>
                )}
                {row.payment_status_note && (
                  <p className="mt-2 border border-business bg-business-dim px-2.5 py-1.5 text-[11px] text-ink">
                    {row.payment_status_note}
                  </p>
                )}
              </div>

              <div className="flex shrink-0 flex-col items-end gap-2">
                <StatusBadge status={row.status} />
                <div className="flex flex-col items-end gap-0.5 text-[11px] text-ink-soft">
                  {row.quoted_amount && (
                    <span className="flex items-center gap-1">
                      <Wallet size={11} /> {money(row.quoted_amount)}
                    </span>
                  )}
                  {row.timeline_days && (
                    <span className="flex items-center gap-1">
                      <Clock size={11} /> {row.timeline_days} days
                    </span>
                  )}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {applications.data && (applications.data.next || applications.data.previous) && (
        <div className="mt-8 flex items-center justify-center gap-3">
          <Button
            variant="ghost"
            disabled={!applications.data.previous}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            Previous
          </Button>
          <span className="font-display text-xs uppercase tracking-wide text-ink-soft">
            Page {page} · {applications.data.count} total
          </span>
          <Button variant="ghost" disabled={!applications.data.next} onClick={() => setPage((p) => p + 1)}>
            Next
          </Button>
        </div>
      )}

      <Label className="mt-10">Note</Label>
      <p className="mt-2 max-w-xl text-[11px] leading-relaxed text-ink-soft">
        Tabs filter the applications on this page. Use the pager to reach the rest.
      </p>
    </>
  )
}
