export class ApiError extends Error {
  status: number
  code: string
  /** Other fields of the error body besides `detail`, e.g. `unit_id` on bulk reading errors. */
  extra: Record<string, unknown>
  constructor(status: number, code: string, extra: Record<string, unknown> = {}) {
    super(code)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.extra = extra
  }
}

const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])
const NO_REFRESH = new Set(['/auth/login', '/auth/refresh'])

function csrfToken(): string | null {
  const m = document.cookie.match(/(?:^|;\s*)tenms_csrf=([^;]*)/)
  return m ? decodeURIComponent(m[1]) : null
}

export type ApiInit = RequestInit & { json?: unknown }

async function send(path: string, init: ApiInit): Promise<Response> {
  const { json, ...rest } = init
  const method = (rest.method ?? 'GET').toUpperCase()
  const headers = new Headers(rest.headers)
  if (json !== undefined) headers.set('Content-Type', 'application/json')
  if (UNSAFE.has(method)) {
    const token = csrfToken()
    if (token) headers.set('X-CSRF-Token', token)
  }
  return fetch(`/api${path}`, {
    ...rest,
    method,
    headers,
    credentials: 'include',
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  })
}

async function toError(res: Response): Promise<ApiError> {
  let code = 'unknown_error'
  let extra: Record<string, unknown> = {}
  try {
    const body = await res.json()
    code = typeof body?.detail === 'string' ? body.detail : 'validation_error'
    if (body && typeof body === 'object' && !Array.isArray(body)) {
      extra = Object.fromEntries(Object.entries(body as Record<string, unknown>).filter(([k]) => k !== 'detail'))
    }
  } catch {
    /* non-JSON body */
  }
  return new ApiError(res.status, code, extra)
}

/** Session-level failures that the auth layer must react to, whichever query hit them. */
export type SessionEvent = 'session_expired' | 'company_access_changed'
const COMPANY_ACCESS_CODES = new Set(['company_suspended', 'company_pending', 'not_a_member', 'no_company'])
const listeners = new Set<(e: SessionEvent) => void>()

export function onSessionEvent(cb: (e: SessionEvent) => void): () => void {
  listeners.add(cb)
  return () => {
    listeners.delete(cb)
  }
}

function emit(e: SessionEvent) {
  for (const cb of listeners) cb(e)
}

let inflightRefresh: Promise<boolean> | null = null

function refreshOnce(): Promise<boolean> {
  if (!inflightRefresh) {
    inflightRefresh = send('/auth/refresh', { method: 'POST' })
      .then((r) => r.ok)
      .catch(() => false)
      .finally(() => {
        inflightRefresh = null
      })
  }
  return inflightRefresh
}

export async function api<T = void>(path: string, init: ApiInit = {}): Promise<T> {
  let res = await send(path, init)
  if (res.status === 401 && !NO_REFRESH.has(path)) {
    if (await refreshOnce()) res = await send(path, init)
  }
  if (!res.ok) {
    const err = await toError(res)
    // Auth endpoints report their own outcome; only data calls signal a session change.
    if (!path.startsWith('/auth/')) {
      if (res.status === 401) emit('session_expired')
      else if (res.status === 403 && COMPANY_ACCESS_CODES.has(err.code)) emit('company_access_changed')
    }
    throw err
  }
  if (res.status === 204) return undefined as T
  const text = await res.text()
  return (text ? JSON.parse(text) : undefined) as T
}
