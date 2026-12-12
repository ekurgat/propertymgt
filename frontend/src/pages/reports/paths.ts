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

/** Whether any of `values` contains the search text (case ignored; empty text matches everything). */
export const matches = (text: string, ...values: (string | null | undefined)[]) => {
  const needle = text.trim().toLowerCase()
  return !needle || values.some((v) => v?.toLowerCase().includes(needle))
}

/** Whole percent of part / whole with integers; null when the whole is zero. */
export const pct = (part: number, whole: number) => (whole > 0 ? Math.round((part * 100) / whole) : null)
