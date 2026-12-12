import type { ArrearsRow } from '../../api/types'
import { fromCents, toCents } from '../../format'

const BUCKETS = ['days_0_30', 'days_31_60', 'days_61_90', 'days_90_plus'] as const

/** Unpaid non-deposit charges of one row (its age buckets), in cents. */
const arrearsCents = (r: ArrearsRow) => BUCKETS.reduce((s, k) => s + toCents(r[k]), 0)

/**
 * Report totals, summed in cents. `active` is the non-deposit arrears of active tenancies:
 * the same figure as the dashboard's arrears card. Moved-out tenancies and unpaid deposits
 * are totalled apart.
 */
export function arrearsTotals(rows: ArrearsRow[]) {
  let active = 0
  let movedOut = 0
  let deposits = 0
  for (const r of rows) {
    if (r.tenancy_status === 'active') active += arrearsCents(r)
    else movedOut += arrearsCents(r)
    deposits += toCents(r.deposit_outstanding)
  }
  return {
    active: fromCents(active),
    movedOut: fromCents(movedOut),
    deposits: fromCents(deposits),
    activeCount: rows.filter((r) => r.tenancy_status === 'active').length,
    movedOutCount: rows.filter((r) => r.tenancy_status !== 'active').length,
  }
}

/** The age bands, youngest first, with the colour each takes in the ageing bars. */
export const AGE_BANDS = [
  { key: 'days_0_30', label: '0–30 days', color: 'var(--mantine-color-slate-4)' },
  { key: 'days_31_60', label: '31–60 days', color: 'var(--mantine-color-amber-5)' },
  { key: 'days_61_90', label: '61–90 days', color: 'var(--mantine-color-orange-6)' },
  { key: 'days_90_plus', label: 'Over 90 days', color: 'var(--mantine-color-red-7)' },
] as const

/** Each band's total over `rows` in cents, with its whole-percent share of the sum (integer maths). */
export function ageing(rows: ArrearsRow[]) {
  const cents = AGE_BANDS.map((b) => rows.reduce((s, r) => s + toCents(r[b.key]), 0))
  const total = cents.reduce((s, c) => s + c, 0)
  return { total, bands: AGE_BANDS.map((b, i) => ({ ...b, cents: cents[i], share: total > 0 ? Math.round((cents[i] * 100) / total) : 0 })) }
}
