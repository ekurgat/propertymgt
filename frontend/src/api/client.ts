export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string) {
    super(code)
    this.name = 'ApiError'
    this.status = status
    this.code = code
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
  try {
    const body = await res.json()
    code = typeof body?.detail === 'string' ? body.detail : 'validation_error'
  } catch {
    /* non-JSON body */
  }
  return new ApiError(res.status, code)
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
  if (!res.ok) throw await toError(res)
  if (res.status === 204) return undefined as T
  const text = await res.text()
  return (text ? JSON.parse(text) : undefined) as T
}
