import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, apiBlob, dispositionFilename } from './client'

function res(status: number, body?: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
  })
}

describe('api client', () => {
  const fetchMock = vi.fn()
  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    document.cookie = 'tenms_csrf=abc; path=/'
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    document.cookie = 'tenms_csrf=; path=/; max-age=0'
  })

  it('adds CSRF header on POST but not GET', async () => {
    fetchMock.mockImplementation(async () => res(200, { ok: true }))
    await api('/things', { method: 'POST', json: { a: 1 } })
    await api('/things')
    const post = fetchMock.mock.calls[0][1] as RequestInit
    const get = fetchMock.mock.calls[1][1] as RequestInit
    expect(new Headers(post.headers).get('X-CSRF-Token')).toBe('abc')
    expect(post.credentials).toBe('include')
    expect(post.body).toBe('{"a":1}')
    expect(new Headers(get.headers).get('X-CSRF-Token')).toBeNull()
  })

  it('refreshes once on 401 then retries', async () => {
    fetchMock
      .mockResolvedValueOnce(res(401, { detail: 'not_authenticated' }))
      .mockResolvedValueOnce(res(204))
      .mockResolvedValueOnce(res(200, { ok: 1 }))
    await expect(api('/things')).resolves.toEqual({ ok: 1 })
    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(fetchMock.mock.calls[1][0]).toBe('/api/auth/refresh')
  })

  it('shares one refresh across concurrent 401s', async () => {
    const seen: Record<string, number> = {}
    fetchMock.mockImplementation(async (url: string) => {
      seen[url] = (seen[url] ?? 0) + 1
      if (url === '/api/auth/refresh') return res(204)
      return seen[url] === 1 ? res(401, { detail: 'not_authenticated' }) : res(200, { url })
    })
    const [a, b] = await Promise.all([api('/a'), api('/b')])
    expect(a).toEqual({ url: '/api/a' })
    expect(b).toEqual({ url: '/api/b' })
    expect(seen['/api/auth/refresh']).toBe(1)
  })

  it('throws ApiError with code, and validation_error for list details', async () => {
    fetchMock.mockResolvedValueOnce(res(409, { detail: 'email_taken' }))
    await expect(api('/x', { method: 'POST' })).rejects.toMatchObject({ status: 409, code: 'email_taken' })
    fetchMock.mockResolvedValueOnce(res(422, { detail: [{ msg: 'bad' }] }))
    const err = await api('/x', { method: 'POST' }).catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.code).toBe('validation_error')
  })

  it('keeps extra error body fields', async () => {
    fetchMock.mockResolvedValueOnce(res(422, { detail: 'reading_below_previous', unit_id: 12 }))
    const err = await api('/readings/bulk', { method: 'POST' }).catch((e) => e)
    expect(err).toMatchObject({ code: 'reading_below_previous', extra: { unit_id: 12 } })
  })

  it('does not refresh on 401 from login', async () => {
    fetchMock.mockResolvedValueOnce(res(401, { detail: 'invalid_credentials' }))
    await expect(api('/auth/login', { method: 'POST', json: {} })).rejects.toMatchObject({
      code: 'invalid_credentials',
    })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('apiBlob returns the body and the Content-Disposition filename, and throws ApiError', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response('%PDF', { status: 200, headers: { 'Content-Type': 'application/pdf', 'Content-Disposition': 'inline; filename="arrears-2026-12-06.pdf"' } }),
    )
    const out = await apiBlob('/reports/arrears?format=pdf')
    expect(out.filename).toBe('arrears-2026-12-06.pdf')
    expect(await out.blob.text()).toBe('%PDF')
    expect((fetchMock.mock.calls[0][1] as RequestInit).credentials).toBe('include')
    fetchMock.mockResolvedValueOnce(res(403, { detail: 'forbidden' }))
    await expect(apiBlob('/reports/arrears?format=pdf')).rejects.toMatchObject({ status: 403, code: 'forbidden' })
  })

  it('reads plain and RFC 5987 filenames', () => {
    expect(dispositionFilename(null)).toBeNull()
    expect(dispositionFilename('inline; filename=rent-roll.pdf')).toBe('rent-roll.pdf')
    expect(dispositionFilename("attachment; filename*=UTF-8''statement%20A1.pdf")).toBe('statement A1.pdf')
  })
})
