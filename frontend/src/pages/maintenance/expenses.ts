import { queryOptions, type QueryClient } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { api } from '../../api/client'
import type { Expense, ExpenseCategory, ExpenseList, ExpensePayMethod } from '../../api/types'
import { todayISO } from '../../dates'

/** Queries, labels and the receipt upload shared by the Expenses tab, its form and the request's Costs section. */

export type ExpenseState = 'all' | 'paid' | 'unpaid' | 'voided'

export interface ExpenseFilters {
  date_from?: string | null
  date_to?: string | null
  property_id?: number | null
  category?: string | null
  state?: ExpenseState
  maintenance_request_id?: number | null
}

export const STATE_OPTIONS: { value: ExpenseState; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'paid', label: 'Paid' },
  { value: 'unpaid', label: 'Not yet paid' },
  { value: 'voided', label: 'Voided' },
]

export const PAY_METHOD_OPTIONS: { value: ExpensePayMethod; label: string }[] = [
  { value: 'cash', label: 'Cash' },
  { value: 'mpesa', label: 'M-Pesa' },
  { value: 'bank', label: 'Bank' },
  { value: 'other', label: 'Other' },
]

export const payMethodLabel = (m: string | null) => PAY_METHOD_OPTIONS.find((o) => o.value === m)?.label ?? '—'

export const expensesKey = (filters: ExpenseFilters) => ['expenses', 'list', filters] as const
export const expenseCategoriesKey = ['expenses', 'categories'] as const

export const expensesQuery = (filters: ExpenseFilters, enabled = true) =>
  queryOptions({
    queryKey: expensesKey(filters),
    enabled,
    queryFn: () => {
      const q = new URLSearchParams()
      if (filters.date_from) q.set('date_from', filters.date_from)
      if (filters.date_to) q.set('date_to', filters.date_to)
      if (filters.property_id) q.set('property_id', String(filters.property_id))
      if (filters.category) q.set('category', filters.category)
      if (filters.state && filters.state !== 'all') q.set('state', filters.state)
      if (filters.maintenance_request_id) q.set('maintenance_request_id', String(filters.maintenance_request_id))
      const qs = q.toString()
      return api<ExpenseList>(`/expenses${qs ? `?${qs}` : ''}`)
    },
  })

/** The categories this company may use (staff_costs only while HR is off); never hard-code them. */
export const expenseCategoriesQuery = (enabled = true) =>
  queryOptions({ queryKey: expenseCategoriesKey, enabled, queryFn: () => api<ExpenseCategory[]>('/expenses/categories'), staleTime: 60_000 })

/** After any expense write: the lists, and the reports built from them. */
export function invalidateExpenses(qc: QueryClient) {
  void qc.invalidateQueries({ queryKey: ['expenses'] })
  void qc.invalidateQueries({ queryKey: ['reports'] })
}

/** First and last day of the current month (Nairobi), the default period of the Expenses tab. */
export function thisMonth(): { from: string; to: string } {
  const today = dayjs(todayISO())
  return { from: today.startOf('month').format('YYYY-MM-DD'), to: today.endOf('month').format('YYYY-MM-DD') }
}

export function categoryLabel(categories: ExpenseCategory[] | undefined, code: string): string {
  const found = categories?.find((c) => c.code === code)
  if (found) return found.label
  const words = code.replace(/_/g, ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** The status shown for a row: a voided expense reads Voided whatever it was before. */
export const expenseStatus = (e: Expense): 'paid' | 'unpaid' | 'voided' => (e.voided ? 'voided' : e.status)

export const receiptPath = (id: number) => `/expenses/${id}/receipt`
export const RECEIPT_ACCEPT = 'application/pdf,image/png,image/jpeg'
export const MAX_RECEIPT_BYTES = 4 * 1024 * 1024
export const RECEIPT_TOO_BIG = 'The receipt must be 4 MB or smaller'

/** A reason to refuse the chosen receipt before uploading it, or null. */
export const receiptFileError = (file: File | null): string | null => (file && file.size > MAX_RECEIPT_BYTES ? RECEIPT_TOO_BIG : null)

/** Attach or replace the expense's receipt (multipart, after the expense itself is saved). */
export function uploadReceipt(id: number, file: File): Promise<Expense> {
  const fd = new FormData()
  fd.append('file', file)
  return api<Expense>(receiptPath(id), { method: 'PUT', body: fd })
}
