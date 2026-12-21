import { queryOptions, type QueryClient } from '@tanstack/react-query'
import { ApiError, api } from '../../api/client'
import type { PayrollLine, PayrollRun, PayrollRunDetail } from '../../api/types'
import { friendlyError } from '../auth/errors'

/** Query keys, fetchers and helpers shared by the payroll run screens. */

export const runsKey = ['payroll', 'runs'] as const
export const runKey = (id: number) => ['payroll', 'run', id] as const

export const runsQuery = () => queryOptions({ queryKey: runsKey, queryFn: () => api<PayrollRun[]>('/payroll/runs') })
export const runQuery = (id: number) => queryOptions({ queryKey: runKey(id), queryFn: () => api<PayrollRunDetail>(`/payroll/runs/${id}`) })

/** After a run or its lines change: refresh the list and that run. */
export function invalidateRuns(qc: QueryClient, id?: number) {
  void qc.invalidateQueries({ queryKey: runsKey })
  if (id !== undefined) void qc.invalidateQueries({ queryKey: runKey(id) })
}

/** Approving or reopening a run settles or restores loan balances: employee Loans tabs must refetch. */
export function invalidateLoans(qc: QueryClient) {
  void qc.invalidateQueries({ queryKey: ['hr', 'employee'] })
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
export const MONTH_OPTIONS = MONTHS.map((label, i) => ({ value: String(i + 1), label }))
export const monthLabel = (year: number, month: number) => `${MONTHS[month - 1] ?? month} ${year}`
export const kindLabel = (k: string) => (k === 'supplementary' ? 'Supplementary' : 'Regular')

export const lineName = (l: PayrollLine) => String(l.snapshot.full_name ?? `Employee ${l.employee_id}`)
export const linePayMethod = (l: PayrollLine) => String(l.snapshot.pay_method ?? '')

export const RATES_CHANGED = 'Statutory rates changed — refresh the payroll first.'

const MESSAGES: Record<string, string> = {
  run_stale: 'Payroll inputs changed since this draft was calculated. Refresh the draft, then approve.',
  net_unreachable: 'The net pay cannot be reached with the current items.',
  line_exists: 'That employee is already on this run.',
  not_supplementary: 'Employees can only be added to a supplementary run.',
  regular_not_approved: 'Approve the regular run for that month before starting a supplementary one.',
  run_exists: 'A payroll run already exists for that month.',
  later_run_exists: 'A later run exists. Reopen only the latest approved run.',
  run_has_payments: 'Some lines are already marked paid, so this run cannot be reopened.',
  no_payslips: 'There are no payslips to show for that choice.',
  line_skipped: 'That employee is skipped in this run.',
}

/**
 * The message for a payroll error. Errors that carry employees name them: `net_negative` names
 * the employee whose deductions exceed their pay, `payment_destination_missing` lists those
 * without payment details.
 */
export function payrollError(err: unknown, lines: PayrollLine[] = []): string {
  if (err instanceof ApiError) {
    if (err.code === 'net_negative') {
      const line = lines.find((l) => l.id === err.extra.line_id) ?? lines.find((l) => l.employee_id === err.extra.employee_id)
      return line ? `${lineName(line)}: ${friendlyError(err)}` : friendlyError(err)
    }
    if (err.code === 'payment_destination_missing') {
      const list = Array.isArray(err.extra.employees) ? (err.extra.employees as { name?: string | null; number?: string | null }[]) : []
      const names = list.map((e) => e.name ?? e.number).filter(Boolean).join(', ')
      return names ? `${friendlyError(err)} Missing for: ${names}.` : friendlyError(err)
    }
    if (err.code === 'run_stale' && err.extra.reason === 'rates_changed') return RATES_CHANGED
    if (MESSAGES[err.code]) return MESSAGES[err.code]
  }
  return friendlyError(err)
}
