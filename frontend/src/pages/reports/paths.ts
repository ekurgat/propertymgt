import { fromCents, toCents } from '../../format'

/** `path` with a `format=` parameter added. */
export const withFormat = (path: string, format: 'csv' | 'pdf') => `${path}${path.includes('?') ? '&' : '?'}format=${format}`

/** Sum 2dp money strings in integer cents. */
export const sumCents = <T,>(rows: T[], pick: (r: T) => string | null) => fromCents(rows.reduce((s, r) => s + toCents(pick(r) ?? '0'), 0))

/** Build `path?k=v&…`, leaving out empty values. */
export function reportPath(base: string, params: Record<string, string | null | undefined>): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v) q.set(k, v)
  const s = q.toString()
  return s ? `${base}?${s}` : base
}
