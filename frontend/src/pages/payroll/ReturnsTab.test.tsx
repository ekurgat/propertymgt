import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { PayrollRun } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { ReturnsTab } from './ReturnsTab'
import type { ReturnsOverview } from './returns'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))
vi.mock('../../ui/tableExport', async (orig) => ({ ...(await orig<typeof import('../../ui/tableExport')>()), downloadBlob: vi.fn() }))
const mocked = vi.mocked(api)
const blob = vi.mocked(apiBlob)

const run = (o: Partial<PayrollRun>): PayrollRun => ({
  id: 9, year: 2026, month: 11, kind: 'regular', sequence: 1, status: 'approved', statutory_rate_id: 1,
  totals: null, approved_at: '2026-11-28T10:00:00Z', created_at: '2026-11-25T10:00:00Z', ...o,
})
let runs: PayrollRun[]
let overview: ReturnsOverview

const base = (): ReturnsOverview => ({
  year: 2026, month: 11, due_date: '2027-01-09', last_approved_at: '2026-11-28T10:00:00+03:00', has_draft: false,
  returns: [
    { key: 'paye', label: 'PAYE', confirmed: false, employees: 12, amount_due: '48000.00', file_ext: 'csv', rows_in_file: 12 },
    { key: 'paye_disabled', label: 'PAYE (disabled persons)', confirmed: true, employees: 0, amount_due: '0.00', file_ext: 'csv', rows_in_file: 0 },
    { key: 'housing_levy', label: 'Housing Levy', confirmed: true, employees: 12, amount_due: '9600.00', file_ext: 'csv', rows_in_file: 12 },
    { key: 'nssf', label: 'NSSF', confirmed: true, employees: 12, amount_due: '20000.00', file_ext: 'xlsx', rows_in_file: 12 },
    { key: 'shif', label: 'SHIF', confirmed: false, employees: 12, amount_due: '17600.00', file_ext: 'csv', rows_in_file: 12 },
  ],
  warnings: [],
  company_numbers_missing: [],
})

beforeEach(() => {
  runs = [run({}), run({ id: 10, month: 12, status: 'draft', approved_at: null })]
  overview = base()
  mocked.mockReset()
  blob.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/payroll/runs') return runs
    if (path.startsWith('/payroll/returns?')) return overview
    throw new Error(`unexpected ${path}`)
  })
})

describe('ReturnsTab', () => {
  it('shows the returns of the latest approved month', async () => {
    renderPage(<ReturnsTab />)
    expect(await screen.findByText('Due by 9 January 2027')).toBeInTheDocument()
    expect(screen.getByText(/Payroll last approved on 28 Nov 2026/)).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/payroll/returns?year=2026&month=11')
    for (const h of ['#', 'Return', 'Employees', 'Amount due', 'Layout'])
      expect(screen.getByRole('columnheader', { name: h })).toBeInTheDocument()
    const row = screen.getByText('Housing Levy').closest('tr')!
    expect(within(row).getByText('9,600.00')).toBeInTheDocument()
    expect(screen.queryByText(/KSh/)).not.toBeInTheDocument()
  })

  it('marks PAYE and SHIF unconfirmed', async () => {
    renderPage(<ReturnsTab />)
    await screen.findByText('Due by 9 January 2027')
    expect(within(screen.getByText('PAYE').closest('tr')!).getByText('Unconfirmed')).toBeInTheDocument()
    expect(within(screen.getByText('SHIF').closest('tr')!).getByText('Unconfirmed')).toBeInTheDocument()
    expect(within(screen.getByText('NSSF').closest('tr')!).queryByText('Unconfirmed')).not.toBeInTheDocument()
    expect(screen.getAllByText('Unconfirmed')).toHaveLength(2)
  })

  it('disables download when nothing is in the file', async () => {
    renderPage(<ReturnsTab />)
    await screen.findByText('Due by 9 January 2027')
    expect(screen.getByRole('button', { name: 'Download PAYE (disabled persons)' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Download PAYE' })).toBeEnabled()
  })

  it('downloads a return file and the summary', async () => {
    blob.mockResolvedValue({ blob: new Blob(['x']), filename: 'paye.csv' })
    const user = userEvent.setup()
    renderPage(<ReturnsTab />)
    await screen.findByText('Due by 9 January 2027')
    await user.click(screen.getByRole('button', { name: 'Download NSSF' }))
    await waitFor(() => expect(blob).toHaveBeenCalledWith('/payroll/returns/nssf/file?year=2026&month=11'))
    await user.click(screen.getByRole('button', { name: 'Download summary' }))
    await waitFor(() => expect(blob).toHaveBeenCalledWith('/payroll/returns/summary?year=2026&month=11'))
  })

  it('shows a friendly error when a download fails', async () => {
    const { ApiError } = await import('../../api/client')
    blob.mockRejectedValue(new ApiError(409, 'nothing_to_file'))
    const user = userEvent.setup()
    renderPage(<ReturnsTab />)
    await screen.findByText('Due by 9 January 2027')
    await user.click(screen.getByRole('button', { name: 'Download NSSF' }))
    expect(await screen.findByText('There is nothing to file for this return in that month.')).toBeInTheDocument()
  })

  it('lists a warning with the employee link and amount', async () => {
    overview.warnings = [
      { return: 'paye', employee_id: 7, employee_number: 'E007', name: 'Jane Wanjiru', code: 'kra_pin_missing', amount: '3500.00' },
      { return: 'all', employee_id: null, employee_number: '', name: '', code: 'draft_run_not_included', amount: null },
    ]
    renderPage(<ReturnsTab />)
    const link = await screen.findByRole('link', { name: /Jane Wanjiru/ })
    expect(link).toHaveAttribute('href', '/hr/employees/7')
    const item = link.closest('li')!
    expect(item).toHaveTextContent(/not in the file/i)
    expect(item).toHaveTextContent('3,500.00')
    expect(screen.getByText(/draft payroll/i)).toBeInTheDocument()
  })

  it('adds nothing by hand when the amount is zero, and words the blank-in-file codes', async () => {
    overview.warnings = [
      { return: 'nssf', employee_id: 7, employee_number: 'E007', name: 'Jane Wanjiru', code: 'id_number_blank', amount: null },
      { return: 'nssf', employee_id: 8, employee_number: 'E008', name: 'Peter Kimani', code: 'kra_pin_blank', amount: null },
      { return: 'paye', employee_id: 9, employee_number: 'E009', name: 'Zero Owed', code: 'kra_pin_missing', amount: '0.00' },
    ]
    renderPage(<ReturnsTab />)
    const jane = (await screen.findByRole('link', { name: /Jane Wanjiru/ })).closest('li')!
    expect(jane).toHaveTextContent('ID number is blank in the file.')
    expect(screen.getByRole('link', { name: /Peter Kimani/ }).closest('li')).toHaveTextContent('KRA PIN is blank in the file.')
    expect(jane).not.toHaveTextContent(/not in the file/)
    expect(screen.getByRole('link', { name: /Zero Owed/ }).closest('li')).not.toHaveTextContent('by hand')
  })

  it('explains why a disabled download is disabled', async () => {
    const user = userEvent.setup()
    renderPage(<ReturnsTab />)
    const button = await screen.findByRole('button', { name: 'Download PAYE (disabled persons)' })
    await user.hover(button.parentElement!)
    expect(await screen.findByText('Nothing to file for this return')).toBeInTheDocument()
  })

  it('shows the missing company numbers alert', async () => {
    overview.company_numbers_missing = ['kra_pin', 'sha_employer_code']
    renderPage(<ReturnsTab />)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('KRA PIN')
    expect(alert).toHaveTextContent('SHA employer code')
    expect(alert).not.toHaveTextContent('NSSF employer number')
    expect(within(alert).getByRole('link', { name: 'Company settings' })).toHaveAttribute('href', '/settings/company')
  })

  it('empty state without approved payroll', async () => {
    runs = [run({ id: 10, month: 12, status: 'draft', approved_at: null })]
    renderPage(<ReturnsTab />)
    expect(await screen.findByText('Approve a payroll to see its returns')).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith(expect.stringMatching(/^\/payroll\/returns\?/))
  })
})
