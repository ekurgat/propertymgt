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
