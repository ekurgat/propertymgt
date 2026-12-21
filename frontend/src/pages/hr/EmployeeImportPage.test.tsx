import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import type { EmployeeImport, MeOut } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { EmployeeImportPage } from './EmployeeImportPage'

let current: MeOut
let permissions: string[] = []
vi.unmock('../../ui/confirm')
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))

const mocked = vi.mocked(api)

const imp = (o: Partial<EmployeeImport> = {}): EmployeeImport => ({
  id: 9, filename: 'staff.csv', status: 'preview', created_at: '2026-12-22T09:00:00+03:00', committed_at: null, uploaded_by_name: 'Ann',
  summary: { rows: 2, valid: 2, invalid: 0, opening_ytd: 1, loans: 1, advances: 0, loan_balance: '12000.00' },
  rows: [
    { line: 2, data: { full_name: 'Jane Wambui', start_date: '2026-01-01', property: 'Elim Springs', pay_method: 'mpesa', pay_basis: 'gross', amount: '45000', grade: 'C1' }, errors: [], employee_id: null, employee_number: null },
    { line: 3, data: { full_name: 'Peter Kimani', start_date: '2026-02-01', property: null, pay_method: 'bank', pay_basis: 'gross', amount: '30000', grade: null }, errors: [], employee_id: null, employee_number: null },
  ],
  ...o,
})
let uploaded: EmployeeImport

beforeEach(() => {
  current = makeMe('company_admin', false, true)
  permissions = []
  uploaded = imp()
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/roles/mine') return { permissions }
    if (path === '/hr/import/preview' && init?.method === 'POST') return uploaded
    if (path === '/hr/import/9/commit') return { ...uploaded, status: 'committed', committed_at: '2026-12-22T09:05:00+03:00' }
    throw new Error(`unexpected ${path}`)
  })
})

async function uploadFile(user: ReturnType<typeof userEvent.setup>) {
  const input = document.querySelector('input[type="file"]') as HTMLInputElement
  await user.upload(input, new File(['Full name\n'], 'staff.csv', { type: 'text/csv' }))
  await user.click(screen.getByRole('button', { name: 'Preview' }))
  await waitFor(() => expect(mocked).toHaveBeenCalledWith('/hr/import/preview', expect.objectContaining({ method: 'POST' })))
  const body = mocked.mock.calls.find(([p]) => p === '/hr/import/preview')![1]!.body as FormData
  expect((body.get('file') as File).name).toBe('staff.csv')
}

describe('EmployeeImportPage', () => {
  it('offers the template download', async () => {
    renderPage(<EmployeeImportPage />)
    const link = await screen.findByRole('link', { name: /download the template/i })
    expect(link).toHaveAttribute('href', '/api/hr/import/template')
    expect(link).toHaveAttribute('download')
  })

  it('needs both hr.manage and payroll.run', async () => {
    current = makeMe('company_staff', false, true)
    permissions = ['hr.manage']
    renderPage(<EmployeeImportPage />)
    expect(await screen.findByText(/does not include importing employees/i)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Preview' })).not.toBeInTheDocument()
  })

  it('previews numbered rows, and commits only after confirming', async () => {
    const user = userEvent.setup()
    renderPage(<EmployeeImportPage />)
    await uploadFile(user)
    const table = await screen.findByRole('table', { name: 'Import rows' })
    expect(within(table).getByText('Jane Wambui')).toBeInTheDocument()
    expect(within(table).getByText('Elim Springs')).toBeInTheDocument()
    const commit = screen.getByRole('button', { name: 'Commit import' })
    expect(commit).toBeEnabled()
    await user.click(commit)
    expect(mocked).not.toHaveBeenCalledWith('/hr/import/9/commit', expect.anything())
    const dialog = await screen.findByRole('dialog', { name: 'Import 2 employees?' })
    expect(dialog).toHaveTextContent('12,000.00')
    expect(dialog).toHaveTextContent(/recovered from the \w+ \d{4} payroll/)
    expect(screen.getByLabelText('First payroll month')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Import' }))
    // loans start in the chosen month (default: this month), sent as its first day
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/hr/import/9/commit', { method: 'POST', json: { first_payroll_month: expect.stringMatching(/^\d{4}-\d{2}-01$/) } }),
    )
    expect(await screen.findByText('Import complete')).toBeInTheDocument()
  })

  it('shows per-row errors and blocks the commit while any row is invalid', async () => {
    const user = userEvent.setup()
    uploaded = imp({
      summary: { rows: 2, valid: 1, invalid: 1, opening_ytd: 0, loans: 0, advances: 0, loan_balance: '0.00' },
      rows: [
        imp().rows[0],
        { ...imp().rows[1], errors: [{ field: 'grade', code: 'unknown_grade' }, { field: 'amount', code: 'amount_outside_grade' }] },
      ],
    })
    renderPage(<EmployeeImportPage />)
    await uploadFile(user)
    expect(await screen.findByText(/Grade: .*not a grade/i)).toBeInTheDocument()
    expect(screen.getByText(/Amount: .*outside the grade/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Commit import' })).toBeDisabled()
  })

  it('names missing columns when the upload is refused', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string) => {
      if (path === '/roles/mine') return { permissions }
      throw new ApiError(422, 'import_columns_missing', { columns: ['full_name', 'pay_basis'] })
    })
    renderPage(<EmployeeImportPage />)
    const input = document.querySelector('input[type="file"]') as HTMLInputElement
    await user.upload(input, new File(['x\n'], 'staff.csv', { type: 'text/csv' }))
    await user.click(screen.getByRole('button', { name: 'Preview' }))
    expect(await screen.findByText(/missing columns: full name, pay basis/i)).toBeInTheDocument()
  })
})
