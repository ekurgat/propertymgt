import type { ReadingFlag, ReadingsGridRow } from '../../api/types'
import { fromCents, toCents, toMoneyString } from '../../format'

/** A reading as typed: a 2-decimal string, null when blank, or 'invalid'. */
export function parseReading(input: string): string | null | 'invalid' {
  if (!input.trim()) return null
  return toMoneyString(input) ?? 'invalid'
}

/** What the grid shows for one unit while its value is being typed. */
export interface LiveRow {
  value: string | null | 'invalid'
  /** current − previous (2 decimals), null without both values. */
  consumption: string | null
  flags: ReadingFlag[]
}

/**
 * Consumption and flags for a typed value, in integer hundredths (no float drift). Mirrors the
 * backend grid: lower_than_previous when below the previous reading, unusual_jump when the
 * consumption is more than 3 × the unit's recent average.
 */
export function liveRow(row: ReadingsGridRow, input: string): LiveRow {
  const value = parseReading(input)
  if (value === null || value === 'invalid' || !row.previous) return { value, consumption: null, flags: [] }
  const used = toCents(value) - toCents(row.previous.value)
  const flags: ReadingFlag[] = []
  if (used < 0) flags.push('lower_than_previous')
  else if (row.average_consumption && toCents(row.average_consumption) > 0 && used > 3 * toCents(row.average_consumption)) flags.push('unusual_jump')
  return { value, consumption: fromCents(used), flags }
}

/** Rows whose typed value is new or differs from the saved reading on the date. */
export function changedReadings(rows: ReadingsGridRow[], values: Record<number, string>) {
  const out: { unit_id: number; value: string }[] = []
  for (const r of rows) {
    const v = parseReading(values[r.unit_id] ?? '')
    if (v === null || v === 'invalid') continue
    if (r.current && toCents(r.current.value) === toCents(v)) continue
    out.push({ unit_id: r.unit_id, value: v })
  }
  return out
}
