import type { MaintenanceReportRow } from '../../api/types'

type Row = Pick<MaintenanceReportRow, 'status' | 'days_open'>

/** How one group of requests (a category, a responsible person, or all of them) was resolved. */
export interface Resolution {
  key: string
  reported: number
  resolved: number
  open: number
  /** Whole percent of the reported that are resolved or closed; null when nothing was reported. */
  rate: number | null
  /** Days from reported to resolved: null when nothing is resolved yet. */
  avgDays: number | null
  medianDays: number | null
  /** Days the longest-waiting open request has been open; null when nothing is open. */
  longestOpen: number | null
}

const isDone = (r: Row) => r.status === 'resolved' || r.status === 'closed'

export function resolution(key: string, rows: Row[]): Resolution {
  const done = rows.filter(isDone).map((r) => r.days_open).sort((a, b) => a - b)
  const open = rows.filter((r) => !isDone(r))
  const mid = done.length >> 1
  return {
    key,
    reported: rows.length,
    resolved: done.length,
    open: open.length,
    rate: rows.length ? Math.round((done.length / rows.length) * 100) : null,
    avgDays: done.length ? done.reduce((s, d) => s + d, 0) / done.length : null,
    medianDays: done.length ? (done.length % 2 ? done[mid] : (done[mid - 1] + done[mid]) / 2) : null,
    longestOpen: open.length ? Math.max(...open.map((r) => r.days_open)) : null,
  }
}

/** One Resolution per group, the most reported first (then by name). */
export function resolutionBy<T extends Row>(rows: T[], group: (r: T) => string): Resolution[] {
  const groups = new Map<string, T[]>()
  for (const r of rows) groups.set(group(r), [...(groups.get(group(r)) ?? []), r])
  return [...groups].map(([key, items]) => resolution(key, items)).sort((a, b) => b.reported - a.reported || a.key.localeCompare(b.key))
}

/** How many resolved requests took at most `days` days. */
export const resolvedWithin = (rows: Row[], days: number) => rows.filter((r) => isDone(r) && r.days_open <= days).length
