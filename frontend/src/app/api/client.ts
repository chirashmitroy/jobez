/**
 * JobEz API client.
 *
 * Adapted from the backend team's `docs/api/api-client.js`, typed and with the
 * pieces a React app needs. Four things every call has to get right:
 *
 *   1. send the session cookies            (credentials: "include")
 *   2. the CSRF header on every write      (X-CSRFToken)
 *   3. refresh once on 401, then retry     (the access cookie lives 15 minutes)
 *   4. turn an error body into one readable message
 *
 * The session cookies are HttpOnly, so nothing here can read them — that is the
 * point. "Am I signed in?" is answered by calling /api/auth/me/, never by
 * inspecting storage.
 */

/** Empty because Vite proxies /api to the backend (see vite.config.ts). */
export const API_BASE = ''

const SAFE_METHODS = ['GET', 'HEAD', 'OPTIONS']

export class ApiError extends Error {
  status: number
  data: unknown
  /** Per-field messages, ready to render under each input. */
  fieldErrors: Record<string, string[]>

  constructor(status: number, data: unknown) {
    super(readableMessage(status, data))
    this.name = 'ApiError'
    this.status = status
    this.data = data
    this.fieldErrors = fieldErrorsFrom(data)
  }

  /** The backend gates the whole app behind an active plan. */
  get needsPlan() {
    return this.status === 403 && /active plan/i.test(this.message)
  }

  /** And behind the privacy notice. */
  get needsConsent() {
    return this.status === 403 && /privacy notice/i.test(this.message)
  }
}

function fieldErrorsFrom(data: unknown): Record<string, string[]> {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return {}
  const obj = data as Record<string, unknown>
  if (typeof obj.detail === 'string') return {}
  const out: Record<string, string[]> = {}
  for (const [key, value] of Object.entries(obj)) {
    out[key] = Array.isArray(value) ? value.map(String) : [String(value)]
  }
  return out
}

function readableMessage(status: number, data: unknown): string {
  if (status === 429) return 'Too many attempts. Please wait a minute and try again.'
  if (status === 0) return 'Cannot reach the server. Is the backend running on port 8000?'
  if (!data || typeof data !== 'object') return `Something went wrong (${status}).`
  const obj = data as Record<string, unknown>
  if (typeof obj.detail === 'string') return obj.detail
  const parts: string[] = []
  for (const [field, messages] of Object.entries(obj)) {
    const text = Array.isArray(messages) ? messages.join(' ') : String(messages)
    parts.push(field === 'non_field_errors' ? text : `${field}: ${text}`)
  }
  return parts.join('\n') || `Something went wrong (${status}).`
}

function getCookie(name: string): string {
  const match = document.cookie.split('; ').find((row) => row.startsWith(`${name}=`))
  return match ? decodeURIComponent(match.split('=')[1]) : ''
}

async function csrfToken(): Promise<string> {
  if (!getCookie('csrftoken')) {
    await fetch(`${API_BASE}/api/auth/csrf/`, { credentials: 'include' })
  }
  return getCookie('csrftoken')
}

// One shared refresh promise, so ten parallel 401s cause one refresh call
// rather than ten racing ones.
let refreshInFlight: Promise<boolean> | null = null

async function refreshSession(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      try {
        const response = await fetch(`${API_BASE}/api/auth/refresh/`, {
          method: 'POST',
          credentials: 'include',
          headers: { 'X-CSRFToken': await csrfToken() },
        })
        return response.ok
      } catch {
        return false
      }
    })().finally(() => {
      refreshInFlight = null
    })
  }
  return refreshInFlight
}

async function readBody(response: Response): Promise<unknown> {
  if (response.status === 204) return null
  const type = response.headers.get('content-type') || ''
  if (type.includes('application/json')) {
    try {
      return await response.json()
    } catch {
      return null
    }
  }
  return response.blob()
}

export type ApiOptions = {
  method?: string
  body?: unknown
  form?: FormData
  signal?: AbortSignal
  alreadyRetried?: boolean
}

export async function api<T = unknown>(path: string, options: ApiOptions = {}): Promise<T> {
  const method = (options.method || 'GET').toUpperCase()
  const headers: Record<string, string> = {}
  let payload: BodyInit | undefined

  if (!SAFE_METHODS.includes(method)) headers['X-CSRFToken'] = await csrfToken()

  if (options.form) {
    payload = options.form // the browser sets the multipart boundary itself
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(options.body)
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: payload,
      credentials: 'include',
      signal: options.signal,
    })
  } catch (error) {
    if ((error as Error)?.name === 'AbortError') throw error
    throw new ApiError(0, null)
  }

  const isAuthCall = path.startsWith('/api/auth/')
  if (response.status === 401 && !isAuthCall && !options.alreadyRetried) {
    if (await refreshSession()) return api<T>(path, { ...options, alreadyRetried: true })
  }

  const data = await readBody(response)
  if (!response.ok) throw new ApiError(response.status, data)
  return data as T
}

/** Uploads. File/Blob values become file fields. */
export function upload<T = unknown>(path: string, fields: Record<string, unknown>) {
  const form = new FormData()
  for (const [key, value] of Object.entries(fields)) {
    if (value !== undefined && value !== null) form.append(key, value as string | Blob)
  }
  return api<T>(path, { method: 'POST', form })
}

/** For <a href>: the browser sends the cookie itself. */
export function downloadUrl(path: string) {
  return `${API_BASE}${path}`
}

/**
 * Cursor-paginated endpoints return absolute URLs. Behind the dev proxy we want
 * the path only, or the request leaves the origin and loses its cookies.
 */
export function samePath(absoluteUrl: string | null): string | null {
  if (!absoluteUrl) return null
  try {
    const url = new URL(absoluteUrl)
    return url.pathname + url.search
  } catch {
    return absoluteUrl
  }
}

/* --------------------------------------------------------------------------
   Live updates
   -------------------------------------------------------------------------- */

export type LiveEvent =
  | { type: 'notification'; payload: LiveNotification }
  | { type: 'message'; payload: LiveMessage }
  | { type: 'conversation'; payload: { conversation_id: number; unread_count: number } }

export type LiveNotification = {
  id: number
  category: string
  title: string
  body: string
  data: Record<string, number | string>
  created_at: string
}

export type LiveMessage = {
  id: number
  conversation_id: number
  sender_id: number
  body: string
  has_attachment: boolean
  attachment_name: string
  risk_decision: string
  created_at: string
}

export type LiveSocket = {
  subscribe: (conversationId: number) => void
  close: () => void
}

/**
 * One socket for the whole signed-in session. Reconnects on drop, but not when
 * the backend closes with 4401 (signed out) — that would loop forever.
 */
export function connectLive(onEvent: (event: LiveEvent) => void): LiveSocket {
  const base = API_BASE || window.location.origin
  const url = `${base.replace(/^http/, 'ws')}/ws/`
  let socket: WebSocket | null = null
  let pingTimer: number | undefined
  let retryTimer: number | undefined
  let closedByUs = false
  const pending: number[] = []

  function open() {
    try {
      socket = new WebSocket(url)
    } catch {
      return
    }
    socket.onopen = () => {
      pingTimer = window.setInterval(() => {
        socket?.send(JSON.stringify({ type: 'ping' }))
      }, 25000)
      while (pending.length) {
        const id = pending.shift()!
        socket?.send(JSON.stringify({ type: 'subscribe', conversation_id: id }))
      }
    }
    socket.onmessage = (message) => {
      try {
        const event = JSON.parse(message.data)
        if (event.type !== 'pong') onEvent(event as LiveEvent)
      } catch {
        /* ignore malformed frames */
      }
    }
    socket.onclose = (closing) => {
      window.clearInterval(pingTimer)
      const signedOut = closing.code === 4401
      if (!closedByUs && !signedOut) retryTimer = window.setTimeout(open, 3000)
    }
    socket.onerror = () => socket?.close()
  }

  open()

  return {
    subscribe(conversationId: number) {
      if (socket?.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: 'subscribe', conversation_id: conversationId }))
      } else {
        pending.push(conversationId)
      }
    },
    close() {
      closedByUs = true
      window.clearInterval(pingTimer)
      window.clearTimeout(retryTimer)
      socket?.close()
    },
  }
}
