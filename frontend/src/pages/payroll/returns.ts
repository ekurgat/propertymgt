import { queryOptions } from '@tanstack/react-query'
import { api, apiBlob } from '../../api/client'
import type { PayrollRun } from '../../api/types'
import { downloadBlob } from '../../ui/tableExport'
import { monthLabel } from './payrollQueries'

/** The statutory returns for one approved month: GET /api/payroll/returns. */

export type ReturnKey = 'paye' | 'paye_disabled' | 'housing_levy' | 'nssf' | 'shif'

export interface ReturnRow {
  key: ReturnKey
  label: string
  /** false while the file layout has not been checked against the authority's template. */
  confirmed: boolean
  employees: number
  amount_due: string
  file_ext: 'csv' | 'xlsx'
  rows_in_file: number
}

export interface ReturnWarning {
  /** A return key, or "all" for a warning about the whole month. */
  return: ReturnKey | 'all'
  employee_id: number | null
  employee_number: string
  name: string
  code: string
  amount: string | null
}

export type CompanyNumber = 'kra_pin' | 'nssf_employer_number' | 'sha_employer_code'

export interface ReturnsOverview {
  year: number
  month: number
  due_date: string
  last_approved_at: string | null
  has_draft: boolean
  returns: ReturnRow[]
  warnings: ReturnWarning[]
  company_numbers_missing: CompanyNumber[]
}

export const returnsKey = (year: number, month: number) => ['payroll', 'returns', year, month] as const
const period = (year: number, month: number) => `year=${year}&month=${month}`

export const returnsQuery = (year: number, month: number) =>
  queryOptions({ queryKey: returnsKey(year, month), queryFn: () => api<ReturnsOverview>(`/payroll/returns?${period(year, month)}`) })

/** Fetch a return file (or the summary PDF) with the session cookies and hand it to the browser. */
export async function downloadReturn(year: number, month: number, key: ReturnRow | 'summary') {
  const path = key === 'summary' ? `/payroll/returns/summary?${period(year, month)}` : `/payroll/returns/${key.key}/file?${period(year, month)}`
  const stem = `${year}-${String(month).padStart(2, '0')}`
  const fallback = key === 'summary' ? `returns-${stem}.pdf` : `${key.key}-${stem}.${key.file_ext}`
  const { blob, filename } = await apiBlob(path)
  downloadBlob(blob, filename ?? fallback)
}

export const COMPANY_NUMBER_LABELS: Record<CompanyNumber, string> = {
  kra_pin: 'KRA PIN',
  nssf_employer_number: 'NSSF employer number',
  sha_employer_code: 'SHA employer code',
}

/** The latest (year, month) among approved or paid runs, or null when there is none. */
export function latestFiledMonth(runs: PayrollRun[]): { year: number; month: number } | null {
  const done = runs.filter((r) => r.status === 'approved' || r.status === 'paid')
  if (done.length === 0) return null
  return done.reduce((a, b) => (b.year * 12 + b.month > a.year * 12 + a.month ? b : a))
}

/** Months with an approved or paid run, newest first, as picker options. */
export function filedMonthOptions(runs: PayrollRun[]) {
  const seen = new Set<number>()
  for (const r of runs) if (r.status === 'approved' || r.status === 'paid') seen.add(r.year * 12 + r.month - 1)
  return [...seen]
    .sort((a, b) => b - a)
    .map((n) => ({ value: `${Math.floor(n / 12)}-${(n % 12) + 1}`, label: monthLabel(Math.floor(n / 12), (n % 12) + 1) }))
}

/** "9 January 2027" for a YYYY-MM-DD date. */
export function longDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  return `${d} ${monthLabel(y, m).split(' ')[0]} ${y}`
}

const LEFT_OUT = new Set(['kra_pin_missing', 'nssf_number_missing', 'id_number_missing'])
const SENTENCES: Record<string, string> = {
  kra_pin_missing: 'has no KRA PIN',
  nssf_number_missing: 'has no NSSF number',
  id_number_missing: 'has no ID number',
  nssf_number_length: 'has an NSSF number of the wrong length',
  id_number_blank: 'ID number is blank in the file',
  kra_pin_blank: 'KRA PIN is blank in the file',
  sha_number_missing: 'has no SHA number',
  disability_cert_missing: 'has no disability certificate number',
}

/** One line for a warning, after the employee's name. */
export function warningText(w: ReturnWarning): string {
  if (w.code === 'draft_run_not_included') return 'A draft payroll exists for this month. It is not included in these returns until it is approved.'
  const what = SENTENCES[w.code] ?? 'needs attention'
  return LEFT_OUT.has(w.code) ? `${what}, so is not in the file.` : `${what}.`
}
export const isLeftOut = (w: ReturnWarning) => LEFT_OUT.has(w.code)

// ---------------------------------------------------------------- P9

/** One employee's year totals on the P9 list: GET /api/payroll/p9. */
export interface P9Row {
  employee_id: number
  number: string | null
  name: string
  gross: string
  chargeable: string
  paye: string
}

export const p9Key = (year: number) => ['payroll', 'p9', year] as const
export const p9Query = (year: number) => queryOptions({ queryKey: p9Key(year), queryFn: () => api<P9Row[]>(`/payroll/p9?year=${year}`) })

/** Years with an approved or paid run, newest first. */
export function p9Years(runs: PayrollRun[]): number[] {
  const years = new Set<number>()
  for (const r of runs) if (r.status === 'approved' || r.status === 'paid') years.add(r.year)
  return [...years].sort((a, b) => b - a)
}

/**
 * The year the P9 tab opens on. January to March: the previous year when it has approved or paid
 * runs (that is when its P9s are handed out). Otherwise the current year when it has approved
 * runs, else the latest year that does, else null.
 */
export function defaultP9Year(runs: PayrollRun[], today: Date = new Date()): number | null {
  const years = p9Years(runs)
  const current = today.getFullYear()
  if (today.getMonth() < 3 && years.includes(current - 1)) return current - 1
  return years.includes(current) ? current : (years[0] ?? null)
}

/** Fetch one employee's P9 (or all of them as one PDF) and hand it to the browser. */
export async function downloadP9(year: number, what: P9Row | 'all') {
  const path = what === 'all' ? `/payroll/p9/all?year=${year}` : `/payroll/p9/${what.employee_id}?year=${year}`
  const fallback = `P9-${year}-${what === 'all' ? 'all' : (what.number ?? what.employee_id)}.pdf`
  const { blob, filename } = await apiBlob(path)
  downloadBlob(blob, filename ?? fallback)
}
