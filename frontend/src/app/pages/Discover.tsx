import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Briefcase, Check, Clock, MapPin, RotateCcw, Undo2, Wallet, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import type { NumberedPage, Project } from '../api/types'
import { useAction, useResource } from '../api/hooks'
import {
  Button,
  EmptyState,
  ErrorState,
  Label,
  PageTitle,
  Skeleton,
  money,
  relativeDate,
} from '../ui/primitives'
import { useToast } from '../state/toast'

/**
 * Swipe discovery.
 *
 * Both directions are real writes, not a local filter: right calls
 * /apply/ and left calls /pass/, and the backend drops passed projects out of
 * the feed from then on. That is why undo only steps the deck back visually
 * and says so — the pass has already happened.
 *
 * Apply here sends an empty cover note. The detail screen is where a proposal
 * gets written; this is the fast triage pass over the same data.
 */
export default function Discover() {
  const navigate = useNavigate()
  const toast = useToast()

  const feed = useResource<NumberedPage<Project>>('/api/projects/')
  const [index, setIndex] = useState(0)
  const [drag, setDrag] = useState({ x: 0, active: false })
  const [history, setHistory] = useState<{ id: number; direction: 'left' | 'right' }[]>([])
  const [leaving, setLeaving] = useState<'left' | 'right' | null>(null)
  const startX = useRef(0)

  const deck = feed.data?.results ?? []
  const current = deck[index]
  const next = deck[index + 1]

  const act = useAction(async (project: Project, direction: 'left' | 'right') => {
    if (direction === 'right') {
      await api(`/api/projects/${project.id}/apply/`, {
        method: 'POST',
        body: { cover_note: 'Applied from Discover — happy to share details.' },
      })
      toast(`Applied to ${project.title}`, 'success')
    } else {
      await api(`/api/projects/${project.id}/pass/`, { method: 'POST' })
    }
    setHistory((previous) => [...previous, { id: project.id, direction }])
  })

  const commit = useCallback(
    async (direction: 'left' | 'right') => {
      if (!current || leaving) return
      setLeaving(direction)
      try {
        await act.run(current, direction)
      } catch {
        // A refused apply (already applied, scam-flagged note, no plan) should
        // not silently eat the card.
        setLeaving(null)
        setDrag({ x: 0, active: false })
        return
      }
      window.setTimeout(() => {
        setIndex((i) => i + 1)
        setDrag({ x: 0, active: false })
        setLeaving(null)
      }, 260)
    },
    [current, leaving, act]
  )

  // Keyboard is a first-class way through the deck, not an afterthought.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'ArrowRight') commit('right')
      if (event.key === 'ArrowLeft') commit('left')
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [commit])

  const onDown = (event: React.PointerEvent) => {
    if (leaving) return
    startX.current = event.clientX
    setDrag({ x: 0, active: true })
    ;(event.target as Element).setPointerCapture?.(event.pointerId)
  }
  const onMove = (event: React.PointerEvent) => {
    if (!drag.active) return
    setDrag({ x: event.clientX - startX.current, active: true })
  }
  const onUp = () => {
    if (!drag.active) return
    if (drag.x > 110) return void commit('right')
    if (drag.x < -110) return void commit('left')
    setDrag({ x: 0, active: false })
  }

  const offset = leaving ? (leaving === 'right' ? 700 : -700) : drag.x
  const rotation = offset / 22
  const yes = offset > 60
  const no = offset < -60

  return (
    <>
      <PageTitle
        eyebrow="Discover"
        title="Swipe through open work"
        sub="Right applies, left hides it from your feed for good. Drag the card, use the buttons, or the arrow keys."
        actions={
          <Button variant="ghost" onClick={() => navigate('/app')}>
            Browse as a list
          </Button>
        }
      />

      {feed.loading && feed.initial ? (
        <div className="mx-auto max-w-sm">
          <Skeleton className="h-[26rem]" />
        </div>
      ) : feed.error ? (
        <ErrorState message={feed.error.message} onRetry={feed.refetch} />
      ) : !current ? (
        <EmptyState
          title={deck.length ? "That's everything for now" : 'No open projects'}
          body={
            deck.length
              ? "You've been through every open project. New ones appear as they're posted."
              : 'Nothing is open that you have not already applied to or passed on.'
          }
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Button
                variant="ghost"
                onClick={() => {
                  setIndex(0)
                  setHistory([])
                  feed.refetch()
                }}
              >
                <RotateCcw size={15} /> Reload the deck
              </Button>
              <Button onClick={() => navigate('/app')}>Browse all</Button>
            </div>
          }
        />
      ) : (
        <div className="flex flex-col items-center">
          <div className="relative h-[26rem] w-full max-w-sm select-none">
            {/* The next card, peeking, so the deck reads as a stack */}
            {next && (
              <div
                aria-hidden
                className="absolute inset-0 scale-[0.95] border border-line bg-white opacity-50"
                style={{ transform: 'scale(0.95) translateY(10px)' }}
              />
            )}

            <article
              onPointerDown={onDown}
              onPointerMove={onMove}
              onPointerUp={onUp}
              onPointerCancel={onUp}
              className="absolute inset-0 flex cursor-grab touch-none flex-col border border-line bg-white p-6 shadow-sm active:cursor-grabbing"
              style={{
                transform: `translateX(${offset}px) rotate(${rotation}deg)`,
                opacity: leaving ? 0 : 1,
                transition: drag.active
                  ? 'none'
                  : 'transform 380ms cubic-bezier(0.22,1,0.36,1), opacity 260ms ease-out',
              }}
            >
              <span
                className="pointer-events-none absolute right-5 top-5 rounded border-2 border-student px-3 py-1 font-display text-sm font-bold uppercase tracking-wider text-student transition-opacity duration-150"
                style={{ opacity: yes ? 1 : 0 }}
              >
                Apply
              </span>
              <span
                className="pointer-events-none absolute left-5 top-5 rounded border-2 border-ink-soft px-3 py-1 font-display text-sm font-bold uppercase tracking-wider text-ink-soft transition-opacity duration-150"
                style={{ opacity: no ? 1 : 0 }}
              >
                Pass
              </span>

              <Label className="mb-2">
                {current.project_type} · {current.industry}
              </Label>
              <h3 className="font-display text-2xl font-semibold leading-tight tracking-tight text-ink">
                {current.title}
              </h3>
              <p className="mt-1 text-xs text-ink-soft">
                {current.owner.name} · {relativeDate(current.created_at)}
              </p>

              <p className="mt-5 line-clamp-[7] flex-1 text-sm leading-relaxed text-ink-soft">
                {current.description}
              </p>

              {current.requirements.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1">
                  {current.requirements.slice(0, 4).map((requirement) => (
                    <span
                      key={requirement.skill_id}
                      className={cn(
                        'border px-1.5 py-0.5 text-[9px] uppercase tracking-wide',
                        requirement.is_mandatory ? 'border-ink text-ink' : 'border-line text-ink-soft'
                      )}
                    >
                      {requirement.skill_name}
                    </span>
                  ))}
                </div>
              )}

              <div className="mt-4 flex flex-col gap-2 border-t border-line pt-4 text-sm">
                <Row icon={<Wallet size={13} />} text={money(current.payment_amount)} strong />
                <Row
                  icon={<MapPin size={13} />}
                  text={
                    current.work_mode === 'REMOTE'
                      ? 'Remote'
                      : current.location_name || current.work_mode.toLowerCase()
                  }
                />
                {current.payment_terms && (
                  <Row icon={<Briefcase size={13} />} text={current.payment_terms} />
                )}
                {current.deadline && (
                  <Row icon={<Clock size={13} />} text={`Due ${current.deadline}`} />
                )}
              </div>
            </article>
          </div>

          <div className="mt-8 flex items-center gap-4">
            <button
              onClick={() => commit('left')}
              disabled={!!leaving || act.pending}
              aria-label="Pass"
              className="flex h-14 w-14 items-center justify-center rounded-full border border-line bg-white text-ink-soft transition-[border-color,color,transform] duration-200 hover:border-ink hover:text-ink active:scale-95 disabled:opacity-40"
            >
              <X size={22} />
            </button>

            <button
              onClick={() => {
                if (!history.length) return
                setHistory((previous) => previous.slice(0, -1))
                setIndex((i) => Math.max(0, i - 1))
                toast('Stepped back — the apply or pass already went through.', 'info')
              }}
              disabled={!history.length}
              aria-label="Step back"
              className="flex h-11 w-11 items-center justify-center rounded-full border border-line bg-white text-ink-soft transition-colors duration-200 hover:text-ink disabled:opacity-35"
            >
              <Undo2 size={17} />
            </button>

            <button
              onClick={() => commit('right')}
              disabled={!!leaving || act.pending}
              aria-label="Apply"
              className="flex h-14 w-14 items-center justify-center rounded-full bg-student text-white transition-[background-color,transform] duration-200 hover:bg-student-soft active:scale-95 disabled:opacity-40"
            >
              <Check size={22} />
            </button>
          </div>

          <p className="mt-5 text-xs text-ink-soft">
            {deck.length - index} left on this page
            {feed.data?.count ? ` · ${feed.data.count} open in total` : ''}
          </p>

          {act.error && (
            <p className="mt-4 max-w-sm whitespace-pre-line border border-red-200 bg-red-50 px-4 py-3 text-center text-xs text-red-800">
              {act.error.message}
            </p>
          )}

          <button
            onClick={() => navigate(`/app/project/${current.id}`)}
            className="mt-6 text-xs text-ink-soft underline-offset-4 hover:text-ink hover:underline"
          >
            Open the full brief instead
          </button>
        </div>
      )}
    </>
  )
}

function Row({
  icon,
  text,
  strong,
}: {
  icon: React.ReactNode
  text: string
  strong?: boolean
}) {
  return (
    <span className="flex items-start gap-2 text-ink-soft">
      <span className="mt-0.5 shrink-0">{icon}</span>
      <span className={cn('line-clamp-2', strong ? 'font-display font-semibold text-ink' : 'text-ink')}>
        {text}
      </span>
    </span>
  )
}
