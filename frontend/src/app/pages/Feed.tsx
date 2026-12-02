import { useMemo, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { Clock, Filter, MapPin, Search, Sparkles, Users, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { Lookup, NumberedPage, Project, Skill } from '../api/types'
import { useDebounced, useResource } from '../api/hooks'
import {
  Button,
  Card,
  EmptyState,
  ErrorState,
  Label,
  PageTitle,
  Skeleton,
  inputClass,
  money,
  relativeDate,
} from '../ui/primitives'
import ProjectDetail from './ProjectDetail'

/**
 * The feed.
 *
 * Filtering happens on the server (the endpoint takes search, type, industry,
 * work_mode, min_payment, skills, ordering, page), so this screen owns the
 * query string and nothing else. Filtering a page of 20 in the browser would
 * quietly lie about the other 49 projects.
 */

const ORDERINGS = [
  { value: '', label: 'Newest' },
  { value: '-payment_amount', label: 'Highest pay' },
  { value: 'payment_amount', label: 'Lowest pay' },
  { value: 'deadline', label: 'Deadline soonest' },
]

const WORK_MODES = [
  { value: '', label: 'Anywhere' },
  { value: 'ONSITE', label: 'On site' },
  { value: 'REMOTE', label: 'Remote' },
  { value: 'HYBRID', label: 'Hybrid' },
]

export default function Feed() {
  const navigate = useNavigate()
  const { projectId } = useParams()
  const [params, setParams] = useSearchParams()

  const [search, setSearch] = useState('')
  const [type, setType] = useState('')
  const [industry, setIndustry] = useState('')
  const [workMode, setWorkMode] = useState('')
  const [minPay, setMinPay] = useState('')
  const [skills, setSkills] = useState<number[]>([])
  const [ordering, setOrdering] = useState('')
  const [page, setPage] = useState(1)
  const [filtersOpen, setFiltersOpen] = useState(false)

  const recommended = params.get('tab') === 'recommended'
  const debouncedSearch = useDebounced(search)

  const types = useResource<Lookup[]>('/api/project-types/')
  const industries = useResource<Lookup[]>('/api/industries/')
  const allSkills = useResource<Skill[]>('/api/skills/')

  const query = useMemo(() => {
    const q = new URLSearchParams()
    if (recommended) q.set('recommended', 'true')
    if (debouncedSearch.trim()) q.set('search', debouncedSearch.trim())
    if (type) q.set('type', type)
    if (industry) q.set('industry', industry)
    if (workMode) q.set('work_mode', workMode)
    if (minPay) q.set('min_payment', minPay)
    if (skills.length) q.set('skills', skills.join(','))
    if (ordering) q.set('ordering', ordering)
    if (page > 1) q.set('page', String(page))
    const text = q.toString()
    return `/api/projects/${text ? `?${text}` : ''}`
  }, [recommended, debouncedSearch, type, industry, workMode, minPay, skills, ordering, page])

  const feed = useResource<NumberedPage<Project>>(query)

  const activeFilters =
    (type ? 1 : 0) + (industry ? 1 : 0) + (workMode ? 1 : 0) + (minPay ? 1 : 0) + skills.length

  const clear = () => {
    setType('')
    setIndustry('')
    setWorkMode('')
    setMinPay('')
    setSkills([])
    setSearch('')
    setPage(1)
  }

  const setTab = (next: 'all' | 'recommended') => {
    setPage(1)
    setParams(next === 'recommended' ? { tab: 'recommended' } : {}, { replace: true })
  }

  return (
    <>
      <PageTitle
        eyebrow="Open projects"
        title="Find work nearby"
        sub="Everything open right now, newest first. Your own projects and ones you've already applied to are left out."
      />

      {/* Tabs */}
      <div className="mb-6 flex flex-wrap gap-1 border-b border-line">
        {[
          { key: 'all' as const, label: 'All open' },
          { key: 'recommended' as const, label: 'Recommended for you' },
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setTab(tab.key)}
            className={cn(
              '-mb-px flex items-center gap-2 border-b-2 px-4 py-2.5 text-[13px] font-medium transition-colors duration-200',
              (tab.key === 'recommended') === recommended
                ? 'border-ink text-ink'
                : 'border-transparent text-ink-soft hover:text-ink'
            )}
          >
            {tab.key === 'recommended' && <Sparkles size={13} />}
            {tab.label}
          </button>
        ))}
      </div>

      {/* Search + filters */}
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <div className="relative min-w-[240px] flex-1">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink-soft" />
          <input
            value={search}
            onChange={(event) => {
              setSearch(event.target.value)
              setPage(1)
            }}
            placeholder="Search projects, skills, companies"
            className={cn(inputClass, 'pl-9')}
          />
        </div>

        <select
          value={ordering}
          onChange={(event) => {
            setOrdering(event.target.value)
            setPage(1)
          }}
          className={cn(inputClass, 'w-auto min-w-[150px]')}
        >
          {ORDERINGS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>

        <Button
          variant={activeFilters ? 'primary' : 'ghost'}
          onClick={() => setFiltersOpen((open) => !open)}
        >
          <Filter size={15} /> Filters
          {activeFilters > 0 && (
            <span className="rounded-full bg-white/20 px-1.5 text-[10px] font-semibold">
              {activeFilters}
            </span>
          )}
        </Button>
      </div>

      {filtersOpen && (
        <div className="mb-6 border border-line bg-white p-5">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <Label className="mb-2">Type</Label>
              <select
                value={type}
                onChange={(event) => {
                  setType(event.target.value)
                  setPage(1)
                }}
                className={inputClass}
              >
                <option value="">All types</option>
                {(types.data ?? []).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <Label className="mb-2">Industry</Label>
              <select
                value={industry}
                onChange={(event) => {
                  setIndustry(event.target.value)
                  setPage(1)
                }}
                className={inputClass}
              >
                <option value="">All industries</option>
                {(industries.data ?? []).map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <Label className="mb-2">Work mode</Label>
              <select
                value={workMode}
                onChange={(event) => {
                  setWorkMode(event.target.value)
                  setPage(1)
                }}
                className={inputClass}
              >
                {WORK_MODES.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <Label className="mb-2">Minimum pay (₹)</Label>
              <input
                value={minPay}
                onChange={(event) => {
                  setMinPay(event.target.value.replace(/\D/g, ''))
                  setPage(1)
                }}
                placeholder="50000"
                inputMode="numeric"
                className={inputClass}
              />
            </div>
          </div>

          <div className="mt-5 border-t border-line pt-5">
            <Label className="mb-2">Skills</Label>
            <div className="flex max-h-28 flex-wrap gap-1.5 overflow-y-auto">
              {(allSkills.data ?? []).map((skill) => {
                const on = skills.includes(skill.id)
                return (
                  <button
                    key={skill.id}
                    onClick={() => {
                      setSkills((previous) =>
                        on ? previous.filter((id) => id !== skill.id) : [...previous, skill.id]
                      )
                      setPage(1)
                    }}
                    className={cn(
                      'border px-2.5 py-1 text-[11px] uppercase tracking-wide transition-colors duration-200',
                      on
                        ? 'border-ink bg-ink text-paper'
                        : 'border-line bg-white text-ink-soft hover:border-ink hover:text-ink'
                    )}
                  >
                    {skill.name}
                  </button>
                )
              })}
            </div>
          </div>

          {activeFilters > 0 && (
            <button
              onClick={clear}
              className="mt-4 inline-flex items-center gap-1.5 text-xs text-ink-soft transition-colors hover:text-ink"
            >
              <X size={13} /> Clear all filters
            </button>
          )}
        </div>
      )}

      <p className="mb-4 text-xs text-ink-soft">
        {feed.loading && feed.initial
          ? 'Loading…'
          : `${feed.data?.count ?? 0} ${feed.data?.count === 1 ? 'project' : 'projects'}`}
      </p>

      {feed.loading && feed.initial ? (
        <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-60" />
          ))}
        </div>
      ) : feed.error ? (
        <ErrorState message={feed.error.message} onRetry={feed.refetch} />
      ) : !feed.data?.results.length ? (
        <EmptyState
          title={recommended ? 'Nothing recommended yet' : 'No projects match these filters'}
          body={
            recommended
              ? 'Recommendations improve once you add skills and a work area to your profile.'
              : 'Try widening the search or clearing a filter.'
          }
          action={
            activeFilters > 0 ? (
              <Button variant="ghost" onClick={clear}>
                Clear filters
              </Button>
            ) : recommended ? (
              <Button onClick={() => setTab('all')}>Browse all projects</Button>
            ) : undefined
          }
        />
      ) : (
        <>
          <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
            {feed.data.results.map((project, index) => (
              <ProjectCard
                key={project.id}
                project={project}
                index={index}
                onOpen={() => navigate(`/app/project/${project.id}`)}
              />
            ))}
          </div>

          {(feed.data.next || feed.data.previous) && (
            <div className="mt-8 flex items-center justify-center gap-3">
              <Button
                variant="ghost"
                disabled={!feed.data.previous}
                onClick={() => {
                  setPage((p) => Math.max(1, p - 1))
                  window.scrollTo({ top: 0, behavior: 'smooth' })
                }}
              >
                Previous
              </Button>
              <span className="font-display text-xs uppercase tracking-wide text-ink-soft">
                Page {page}
              </span>
              <Button
                variant="ghost"
                disabled={!feed.data.next}
                onClick={() => {
                  setPage((p) => p + 1)
                  window.scrollTo({ top: 0, behavior: 'smooth' })
                }}
              >
                Next
              </Button>
            </div>
          )}
        </>
      )}

      {projectId && (
        <ProjectDetail
          projectId={Number(projectId)}
          onClose={() => navigate(recommended ? '/app?tab=recommended' : '/app')}
          onApplied={() => feed.refetch()}
        />
      )}
    </>
  )
}

export function ProjectCard({
  project,
  index = 0,
  onOpen,
}: {
  project: Project
  index?: number
  onOpen: () => void
}) {
  return (
    <Card
      interactive
      onClick={onOpen}
      className="flex flex-col p-5"
      style={{
        // A short stagger so a page of results arrives as one gesture rather
        // than twenty things appearing at once.
        animation: `jz-rise 460ms cubic-bezier(0.22,1,0.36,1) ${Math.min(index, 8) * 45}ms both`,
      }}
    >
      <div className="mb-3 flex items-start justify-between gap-3">
        <Label>{project.project_type}</Label>
        <div className="flex shrink-0 items-center gap-1.5">
          {project.is_new && (
            <span className="rounded bg-student px-2 py-0.5 font-display text-[9px] font-semibold uppercase tracking-wide text-white">
              New
            </span>
          )}
          {project.work_mode === 'REMOTE' && (
            <span className="rounded border border-line px-2 py-0.5 font-display text-[9px] font-semibold uppercase tracking-wide text-ink-soft">
              Remote
            </span>
          )}
        </div>
      </div>

      <h3 className="font-display text-xl font-semibold leading-tight tracking-tight text-ink">
        {project.title}
      </h3>
      <p className="mt-1 text-xs text-ink-soft">
        {project.owner.name} · {project.industry}
      </p>

      <p className="mt-3 line-clamp-3 flex-1 text-sm leading-relaxed text-ink-soft">
        {project.description}
      </p>

      {project.requirements.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1">
          {project.requirements.slice(0, 3).map((requirement) => (
            <span
              key={requirement.skill_id}
              className={cn(
                'border px-1.5 py-0.5 text-[9px] uppercase tracking-wide',
                requirement.is_mandatory
                  ? 'border-ink/30 text-ink'
                  : 'border-line text-ink-soft'
              )}
            >
              {requirement.skill_name}
            </span>
          ))}
        </div>
      )}

      <div className="mt-5 flex items-center justify-between border-t border-line pt-4">
        <span className="font-display text-base font-semibold text-ink">
          {money(project.payment_amount)}
        </span>
        <div className="flex items-center gap-3 text-[11px] text-ink-soft">
          {project.applicant_count > 0 && (
            <span className="flex items-center gap-1">
              <Users size={11} /> {project.applicant_count}
            </span>
          )}
          {project.distance_km !== null && (
            <span className="flex items-center gap-1">
              <MapPin size={11} /> {project.distance_km.toFixed(1)} km
            </span>
          )}
          <span className="flex items-center gap-1">
            <Clock size={11} /> {relativeDate(project.created_at)}
          </span>
        </div>
      </div>
    </Card>
  )
}
