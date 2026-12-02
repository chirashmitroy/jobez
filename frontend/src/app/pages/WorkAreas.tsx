import { useState } from 'react'
import { MapPin, Plus, Trash2 } from 'lucide-react'
import { cn } from '@/lib/utils'
import { api } from '../api/client'
import { useAction, useDebounced, useResource } from '../api/hooks'
import { Button, Label, Skeleton, inputClass } from '../ui/primitives'
import { useToast } from '../state/toast'

/**
 * Work areas — where you are willing to travel to.
 *
 * Not decoration: the backend refuses an application to an on-site project
 * until you have at least one, and distance is a scored component in the
 * ranking. So this lives on the profile with that stated, and the apply flow
 * links here when it hits that rule.
 */

export type Locality = {
  id: number
  name: string
  city: string
  latitude: string
  longitude: string
  default_radius_km: string
}

export type WorkArea = {
  id: number
  label: string
  locality: number | null
  latitude: string
  longitude: string
  radius_km: string
}

export default function WorkAreas() {
  const toast = useToast()
  const areas = useResource<WorkArea[]>('/api/me/work-areas/')
  const [adding, setAdding] = useState(false)
  const [search, setSearch] = useState('')
  const [picked, setPicked] = useState<Locality | null>(null)
  const [radius, setRadius] = useState('15')
  const [label, setLabel] = useState('')

  const debounced = useDebounced(search)
  const localities = useResource<Locality[]>(
    adding ? `/api/localities/${debounced.trim() ? `?search=${encodeURIComponent(debounced.trim())}` : ''}` : null
  )

  const add = useAction(async () => {
    if (!picked) return
    const created = await api<WorkArea>('/api/me/work-areas/', {
      method: 'POST',
      body: {
        label: label.trim() || picked.name,
        locality: picked.id,
        radius_km: radius,
      },
    })
    areas.setData((previous) => [...(previous ?? []), created])
    setAdding(false)
    setPicked(null)
    setSearch('')
    setLabel('')
    toast('Work area added', 'success')
    return created
  })

  const remove = useAction(async (id: number) => {
    await api(`/api/me/work-areas/${id}/`, { method: 'DELETE' })
    areas.setData((previous) => (previous ?? []).filter((a) => a.id !== id))
    toast('Work area removed', 'info')
  })

  const list = areas.data ?? []

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <Label>Where you work</Label>
        {!adding && (
          <Button variant="quiet" size="sm" onClick={() => setAdding(true)}>
            <Plus size={14} /> Add
          </Button>
        )}
      </div>

      {areas.loading && areas.initial ? (
        <Skeleton className="h-16" />
      ) : list.length ? (
        <div className="flex flex-col gap-2">
          {list.map((area) => (
            <div
              key={area.id}
              className="flex items-center justify-between gap-3 border border-line bg-paper-dim/50 px-3 py-2.5"
            >
              <span className="flex min-w-0 items-center gap-2">
                <MapPin size={13} className="shrink-0 text-ink-soft" />
                <span className="min-w-0">
                  <span className="block truncate text-sm text-ink">{area.label}</span>
                  <span className="block text-[11px] text-ink-soft">
                    travels up to {Number(area.radius_km)} km
                  </span>
                </span>
              </span>
              <button
                onClick={() => remove.run(area.id).catch(() => {})}
                disabled={remove.pending}
                aria-label={`Remove ${area.label}`}
                className="shrink-0 p-1 text-ink-soft transition-colors hover:text-red-700 disabled:opacity-40"
              >
                <Trash2 size={14} />
              </button>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm leading-relaxed text-ink-soft">
          None yet. On-site projects can't be applied to without one, and distance counts toward
          your match score.
        </p>
      )}

      {adding && (
        <div className="mt-4 border border-line bg-paper-dim/50 p-4">
          <Label className="mb-2">Find your area</Label>
          <input
            value={search}
            onChange={(event) => {
              setSearch(event.target.value)
              setPicked(null)
            }}
            placeholder="Navrangpura, Satellite, Bodakdev…"
            className={inputClass}
            autoFocus
          />

          {!picked && (
            <div className="mt-2 max-h-40 overflow-y-auto border border-line bg-white">
              {localities.loading && localities.initial ? (
                <div className="p-3">
                  <Skeleton className="h-8" />
                </div>
              ) : (localities.data ?? []).length === 0 ? (
                <p className="p-3 text-xs text-ink-soft">
                  {debounced.trim() ? 'Nothing matches that.' : 'Start typing to search.'}
                </p>
              ) : (
                (localities.data ?? []).slice(0, 20).map((locality) => (
                  <button
                    key={locality.id}
                    onClick={() => {
                      setPicked(locality)
                      setRadius(String(Number(locality.default_radius_km)))
                      setLabel(locality.name)
                    }}
                    className="flex w-full items-center justify-between gap-2 border-b border-line px-3 py-2 text-left transition-colors last:border-0 hover:bg-paper-dim"
                  >
                    <span className="text-sm text-ink">{locality.name}</span>
                    <span className="text-[11px] text-ink-soft">{locality.city}</span>
                  </button>
                ))
              )}
            </div>
          )}

          {picked && (
            <div className="mt-3 flex flex-col gap-3">
              <p className="border border-student/30 bg-student-dim px-3 py-2 text-xs text-student">
                {picked.name}, {picked.city}
              </p>
              <div className="flex gap-2">
                <input
                  value={label}
                  onChange={(event) => setLabel(event.target.value)}
                  placeholder="Label (Home, Office…)"
                  className={inputClass}
                />
                <input
                  value={radius}
                  onChange={(event) => setRadius(event.target.value.replace(/[^\d.]/g, ''))}
                  placeholder="km"
                  inputMode="decimal"
                  className={cn(inputClass, 'w-24')}
                />
              </div>
              <p className="text-[11px] text-ink-soft">
                How far you'll travel from there, 0.5 to 100 km.
              </p>
            </div>
          )}

          {add.error && <p className="mt-2 text-xs text-red-700">{add.error.message}</p>}

          <div className="mt-3 flex justify-end gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setAdding(false)
                setPicked(null)
                setSearch('')
              }}
            >
              Cancel
            </Button>
            <Button
              size="sm"
              disabled={!picked}
              loading={add.pending}
              onClick={() => add.run().catch(() => {})}
            >
              Add area
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
