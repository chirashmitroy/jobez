import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { ApiError, api, connectLive, type LiveEvent, type LiveSocket } from '../api/client'
import type { Notification, Session } from '../api/types'

/**
 * Session + live connection for the whole signed-in app.
 *
 * The backend decides what a user still has to do (consent, name, phone, plan)
 * and reports it on every /api/auth/me/. We never duplicate those rules in the
 * UI; we read the flags and route. That way a backend change can't leave the
 * frontend letting someone into a screen the API will refuse.
 */

export type Gate = 'loading' | 'signed-out' | 'deletion' | 'consent' | 'profile' | 'phone' | 'plan' | 'ready'

export function gateFor(session: Session | null): Gate {
  if (!session) return 'signed-out'
  if (session.erasure_pending) return 'deletion'
  if (session.consent_required) return 'consent'
  if (!session.profile.first_name) return 'profile'
  if (!session.phone_verified) return 'phone'
  if (!session.has_active_plan) return 'plan'
  return 'ready'
}

type Ctx = {
  session: Session | null
  gate: Gate
  loading: boolean
  /** True when the backend could not be reached at all. */
  offline: boolean
  refresh: () => Promise<Session | null>
  setSession: (session: Session | null) => void
  signOut: () => Promise<void>

  notifications: Notification[]
  unreadCount: number
  markNotificationsRead: (ids: number[]) => Promise<void>

  /** conversation id → unread count, kept live by the socket. */
  unreadByConversation: Record<number, number>
  /** Fires whenever a message arrives, so an open chat can append it. */
  onMessage: (handler: (event: LiveEvent) => void) => () => void
  subscribeConversation: (id: number) => void
  live: LiveSocket | null
}

const SessionContext = createContext<Ctx | null>(null)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const [loading, setLoading] = useState(true)
  const [offline, setOffline] = useState(false)
  const [notifications, setNotifications] = useState<Notification[]>([])
  const [unreadByConversation, setUnreadByConversation] = useState<Record<number, number>>({})
  const liveRef = useRef<LiveSocket | null>(null)
  const handlers = useRef(new Set<(event: LiveEvent) => void>())

  const refresh = useCallback(async () => {
    try {
      const next = await api<Session>('/api/auth/me/')
      setSession(next)
      setOffline(false)
      return next
    } catch (caught) {
      const error = caught as ApiError
      if (error.status === 0) setOffline(true)
      // 403 here means consent is missing or deletion is pending. The body
      // carries no profile, so we keep whatever we had and let the gate route.
      if (error.status !== 403) setSession(null)
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  // App start: get the CSRF cookie, then ask who we are.
  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        await fetch('/api/auth/csrf/', { credentials: 'include' })
      } catch {
        if (!cancelled) setOffline(true)
      }
      if (!cancelled) await refresh()
    })()
    return () => {
      cancelled = true
    }
  }, [refresh])

  const gate = gateFor(session)
  const ready = gate === 'ready'

  // One socket, opened only once the account is fully usable. Opening it
  // earlier just gets closed with 4401.
  useEffect(() => {
    if (!ready) return
    const socket = connectLive((event) => {
      handlers.current.forEach((handler) => handler(event))
      if (event.type === 'notification') {
        setNotifications((previous) => {
          if (previous.some((n) => n.id === event.payload.id)) return previous
          return [{ ...event.payload, is_read: false, read_at: null }, ...previous].slice(0, 60)
        })
      }
      if (event.type === 'conversation') {
        setUnreadByConversation((previous) => ({
          ...previous,
          [event.payload.conversation_id]: event.payload.unread_count,
        }))
      }
    })
    liveRef.current = socket
    return () => {
      socket.close()
      liveRef.current = null
    }
  }, [ready])

  // First page of notifications, so the bell has a count before anything arrives.
  useEffect(() => {
    if (!ready) return
    api<{ results: Notification[] }>('/api/notifications/')
      .then((page) => setNotifications(page.results ?? []))
      .catch(() => {
        /* the bell is not worth an error screen */
      })
  }, [ready])

  const markNotificationsRead = useCallback(async (ids: number[]) => {
    if (!ids.length) return
    setNotifications((previous) =>
      previous.map((n) => (ids.includes(n.id) ? { ...n, is_read: true } : n))
    )
    try {
      await api('/api/notifications/read/', { method: 'POST', body: { ids } })
    } catch {
      /* the optimistic update stands; the next fetch corrects it */
    }
  }, [])

  const signOut = useCallback(async () => {
    try {
      await api('/api/auth/logout/', { method: 'POST' })
    } catch {
      /* signing out locally matters more than the call succeeding */
    }
    liveRef.current?.close()
    setSession(null)
    setNotifications([])
    setUnreadByConversation({})
  }, [])

  const onMessage = useCallback((handler: (event: LiveEvent) => void) => {
    handlers.current.add(handler)
    return () => {
      handlers.current.delete(handler)
    }
  }, [])

  const subscribeConversation = useCallback((id: number) => {
    liveRef.current?.subscribe(id)
  }, [])

  const unreadCount = useMemo(
    () => notifications.filter((n) => !n.is_read).length,
    [notifications]
  )

  const value: Ctx = {
    session,
    gate: loading ? 'loading' : gate,
    loading,
    offline,
    refresh,
    setSession,
    signOut,
    notifications,
    unreadCount,
    markNotificationsRead,
    unreadByConversation,
    onMessage,
    subscribeConversation,
    live: liveRef.current,
  }

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}

export function useSession() {
  const ctx = useContext(SessionContext)
  if (!ctx) throw new Error('useSession must be used inside <SessionProvider>')
  return ctx
}

/** The signed-in profile, for screens that already passed the gate. */
export function useMe() {
  const { session } = useSession()
  return session?.profile ?? null
}
