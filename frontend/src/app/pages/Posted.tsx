import { useNavigate } from 'react-router-dom'
import { Clock, Eye, Plus, Users, Wallet } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { NumberedPage, Project } from '../api/types'
import { useResource } from '../api/hooks'
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  Label,
  PageTitle,
  Skeleton,
  formatDate,
  money,
  relativeDate,
} from '../ui/primitives'

/** Projects I posted, each a door into its ranked applicants. */
export default function Posted() {
  const navigate = useNavigate()
  const projects = useResource<NumberedPage<Project>>('/api/projects/mine/')
  const rows = projects.data?.results ?? []

  return (
    <>
      <PageTitle
        eyebrow="Posted"
        title="Your projects"
        sub="Everything you've put out for people to apply to. Open one to see its ranked applicants."
        actions={
          <Button variant="yellow" onClick={() => navigate('/app/posted/new')} className="hidden md:inline-flex">
            <Plus size={15} /> New project
          </Button>
        }
      />

      {projects.loading && projects.initial ? (
        <div className="flex flex-col gap-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-32" />
          ))}
        </div>
      ) : projects.error ? (
        <ErrorState message={projects.error.message} onRetry={projects.refetch} />
      ) : rows.length === 0 ? (
        <EmptyState
          title="You haven't posted anything yet"
          body="Post what you need done and people nearby can apply. Ranking does the shortlisting for you."
          action={
            <Button variant="yellow" onClick={() => navigate('/app/posted/new')}>
              <Plus size={15} /> Post a project
            </Button>
          }
        />
      ) : (
        <div className="flex flex-col gap-4">
          {rows.map((project, index) => (
            <Card
              key={project.id}
              interactive
              onClick={() => navigate(`/app/posted/${project.id}`)}
              className="p-5"
              style={{
                animation: `jz-rise 420ms cubic-bezier(0.22,1,0.36,1) ${Math.min(index, 8) * 50}ms both`,
              }}
            >
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="mb-1.5 flex flex-wrap items-center gap-2">
                    <Label>{project.project_type}</Label>
                    <span
                      className={cn(
                        'rounded px-2 py-0.5 font-display text-[9px] font-semibold uppercase tracking-wide',
                        project.status === 'ACTIVE'
                          ? 'bg-student-dim text-student'
                          : project.status === 'COMPLETED'
                            ? 'bg-ink text-paper'
                            : 'bg-paper-dim text-ink-soft'
                      )}
                    >
                      {project.status.toLowerCase()}
                    </span>
                    {project.under_review && (
                      <span className="flex items-center gap-1 rounded bg-business-dim px-2 py-0.5 font-display text-[9px] font-semibold uppercase tracking-wide text-business-ink">
                        <Eye size={9} /> Under review
                      </span>
                    )}
                  </div>

                  <h3 className="font-display text-xl font-semibold tracking-tight text-ink">
                    {project.title}
                  </h3>
                  <p className="mt-1 line-clamp-2 max-w-2xl text-sm leading-relaxed text-ink-soft">
                    {project.description}
                  </p>

                  <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-[11px] text-ink-soft">
                    <span className="flex items-center gap-1">
                      <Wallet size={11} /> {money(project.payment_amount)}
                    </span>
                    {project.deadline && (
                      <span className="flex items-center gap-1">
                        <Clock size={11} /> due {formatDate(project.deadline)}
                      </span>
                    )}
                    <span>Posted {relativeDate(project.created_at)}</span>
                  </div>
                </div>

                <div className="flex shrink-0 flex-col items-center gap-1 border border-line bg-paper-dim/60 px-5 py-3">
                  <span className="font-display text-2xl font-semibold leading-none text-ink">
                    {project.applicant_count}
                  </span>
                  <span className="flex items-center gap-1 font-display text-[9px] uppercase tracking-[0.12em] text-ink-soft">
                    <Users size={10} /> applicants
                  </span>
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Mobile compose */}
      <button
        onClick={() => navigate('/app/posted/new')}
        aria-label="New project"
        className="fixed bottom-6 right-6 z-40 flex h-14 w-14 items-center justify-center rounded-full bg-business text-ink shadow-lg transition-transform duration-200 active:scale-95 md:hidden"
      >
        <Plus size={22} />
      </button>
    </>
  )
}
