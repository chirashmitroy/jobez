import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, api } from './client'

/**
 * Small data-fetching hooks.
 *
 * Deliberately not React Query: this app has no server-state library installed
 * and adding one for a demo would be a bigger change than the screens need.
 * What these give you is the part that actually matters — a real loading state,
 * a real error state, cancellation on unmount, and a refetch handle — so no
 * screen has to invent its own.
 */

export type Resource<T> = {
  data: T | undefined
  error: ApiError | null
  loading: boolean
  /** True only on the very first load, so refreshes don't flash skeletons. */
  initial: boolean
  refetch: () => void
  setData: (updater: T | ((previous: T | undefined) => T)) => void
}

export function useResource<T>(
  path: string | null,
  deps: unknown[] = [],
  options: { enabled?: boolean } = {}
): Resource<T> {
  const enabled = options.enabled !== false && path !== null
  const [data, setData] = useState<T | undefined>(undefined)
  const [error, setError] = useState<ApiError | null>(null)
  const [loading, setLoading] = useState(enabled)
  const [initial, setInitial] = useState(true)
  const [tick, setTick] = useState(0)
  const alive = useRef(true)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  useEffect(() => {
    if (!enabled || !path) {
      setLoading(false)
      return
    }
    const controller = new AbortController()
    setLoading(true)
    api<T>(path, { signal: controller.signal })
      .then((result) => {
        if (controller.signal.aborted) return
        setData(result)
        setError(null)
      })
      .catch((caught) => {
        if (controller.signal.aborted || caught?.name === 'AbortError') return
        setError(caught instanceof ApiError ? caught : new ApiError(0, null))
      })
      .finally(() => {
        if (controller.signal.aborted) return
        setLoading(false)
        setInitial(false)
      })
    return () => controller.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, enabled, tick, ...deps])

  const refetch = useCallback(() => setTick((t) => t + 1), [])

  const update = useCallback((updater: T | ((previous: T | undefined) => T)) => {
    setData((previous) =>
      typeof updater === 'function' ? (updater as (p: T | undefined) => T)(previous) : updater
    )
  }, [])

  return { data, error, loading, initial, refetch, setData: update }
}

/**
 * A write with its own pending and error state, so buttons can disable
 * themselves and forms can show field errors without each screen repeating it.
 */
export function useAction<Args extends unknown[], T>(
  fn: (...args: Args) => Promise<T>
): {
  run: (...args: Args) => Promise<T | undefined>
  pending: boolean
  error: ApiError | null
  fieldErrors: Record<string, string[]>
  reset: () => void
} {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)
  const alive = useRef(true)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  const run = useCallback(
    async (...args: Args) => {
      setPending(true)
      setError(null)
      try {
        const result = await fn(...args)
        return result
      } catch (caught) {
        const apiError = caught instanceof ApiError ? caught : new ApiError(0, null)
        if (alive.current) setError(apiError)
        throw apiError
      } finally {
        if (alive.current) setPending(false)
      }
    },
    [fn]
  )

  return {
    run: run as (...args: Args) => Promise<T | undefined>,
    pending,
    error,
    fieldErrors: error?.fieldErrors ?? {},
    reset: () => setError(null),
  }
}

/** Debounce for search boxes, so typing doesn't fire a request per keystroke. */
export function useDebounced<T>(value: T, ms = 350): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const id = window.setTimeout(() => setDebounced(value), ms)
    return () => window.clearTimeout(id)
  }, [value, ms])
  return debounced
}
