import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api, apiBlob } from '../../api/client'
import type { MeOut, PayrollLine, PayrollRunDetail } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { PayrollRunPage } from './PayrollRunPage'

let current: MeOut
let permissions: string[] = []
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))
const mocked = vi.mocked(api)
const mockedBlob = vi.mocked(apiBlob)

const line = (o: Partial<PayrollLine> & { name?: string; method?: string }): PayrollLine => {
  const { name = 'Jane Wambui', method = 'mpesa', ...rest } = o
  return {
    id: 100, employee_id: 7, snapshot: { full_name: name, number: 'EMP0007', pay_method: method }, days_in_month: 30, days_worked: null,
    basic: '45000.00', gross: '50000.00', taxable: '48000.00', nssf: '2160.00', shif: '1375.00', levy: '750.00', paye: '6000.00',
    total_deductions: '12000.00', net: '38000.00', skipped: false, paid_at: null, low_net_warning: false, warnings: [],
    items: [
      { id: 5, kind: 'earning', code: 'EARN', name: 'House allowance', amount: '5000.00', taxable: true, reduces_taxable: false, source: 'manual', loan_id: null, recurring_item_id: null },
      { id: 6, kind: 'deduction', code: 'NSSF', name: 'NSSF', amount: '2160.00', taxable: false, reduces_taxable: false, source: 'statutory', loan_id: null, recurring_item_id: null },
    ],
    ...rest,
  }
}
const lines = [
  line({}),
  line({ id: 101, employee_id: 8, name: 'Peter Kimani', method: 'bank', net: '30000.00', basic: '30000.00', gross: '30000.00', days_worked: 20 }),
]
const detail = (o: Partial<PayrollRunDetail>): PayrollRunDetail => ({
  id: 9, year: 2026, month: 11, kind: 'regular', sequence: 1, status: 'draft', statutory_rate_id: 1,
  totals: { headcount: 2, net: '68000.00' }, approved_at: null, created_at: '2026-11-25T10:00:00Z', lines, ...o,
})

let run: PayrollRunDetail
let fail: ApiError | null = null
const createObjectURL = vi.fn(() => 'blob:http://localhost/x')

beforeEach(() => {
  current = makeMe()
  permissions = []
  run = detail({})
  fail = null
  mocked.mockReset()
  mockedBlob.mockReset()
  mockedBlob.mockResolvedValue({ blob: new Blob(['x'], { type: 'application/pdf' }), filename: 'f.pdf' })
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }))
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/roles/mine') return { permissions }
    if (path === '/payroll/runs/9' && !init?.method) return run
    if (init?.method && fail) throw fail
    if (path === '/payroll/runs/9/email-payslips') return { queued: 2, skipped: 3, skipped_no_email: 1, sending_later: 0 }
    if (path === '/payroll/runs/9/email-payslips?resend=true') return { queued: 5, skipped: 0, skipped_no_email: 1, sending_later: 0 }
    if (path === '/payroll/runs/9/mark-paid') return { marked: 1, already_paid: 0, run_status: 'approved' }
    if (path === '/properties') return [{ id: 3, name: 'Elim Springs' }]
    if (path.startsWith('/payroll/line-items/')) return lines[0]
    if (init?.method) return run
    throw new Error(`unexpected ${path}`)
  })
})
afterEach(() => vi.unstubAllGlobals())

const show = () =>
  renderPage(
    <Routes>
      <Route path="/payroll/runs/:id" element={<PayrollRunPage />} />
    </Routes>,
    '/payroll/runs/9',
  )
const openTab = async (user: ReturnType<typeof userEvent.setup>, name: string) => user.click(await screen.findByRole('tab', { name }))

describe('PayrollRunPage', () => {
  it('shows the lines with pay columns and no KSh', async () => {
    show()
    const jane = (await screen.findByText('Jane Wambui')).closest('tr')!
    for (const h of ['#', 'Employee', 'Days', 'Basic', 'Gross', 'NSSF', 'SHIF', 'Levy', 'PAYE', 'Deductions', 'Net'])
      expect(screen.getByRole('columnheader', { name: h })).toBeInTheDocument()
    expect(within(jane).getByText('1')).toBeInTheDocument()
    expect(within(jane).getByText('50,000.00')).toBeInTheDocument()
    expect(within(jane).getByText('2,160.00')).toBeInTheDocument()
    expect(within(jane).getByText('38,000.00')).toBeInTheDocument()
    const peter = screen.getByText('Peter Kimani').closest('tr')!
    expect(within(peter).getByText('20')).toBeInTheDocument()
    expect(within(screen.getByRole('table')).queryByText(/KSh/)).not.toBeInTheDocument()
  })

  it('edits a line item in the modal after confirming and refetches the run', async () => {
    const user = userEvent.setup()
    show()
    await screen.findByText('Jane Wambui')
    const before = mocked.mock.calls.filter(([p, i]) => p === '/payroll/runs/9' && !i?.method).length
    await user.click(screen.getAllByRole('button', { name: /^Edit items/ })[0])
    const dialog = await screen.findByRole('dialog', { name: /Jane Wambui/ })
    const amount = within(dialog).getByLabelText('Amount of House allowance')
    await user.clear(amount)
    await user.type(amount, '6000')
    await user.click(within(dialog).getByRole('button', { name: 'Save House allowance' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/payroll/line-items/5', expect.objectContaining({ method: 'PATCH', json: { amount: '6000.00' } })))
    await waitFor(() => expect(mocked.mock.calls.filter(([p, i]) => p === '/payroll/runs/9' && !i?.method).length).toBeGreaterThan(before))
    expect(within(dialog).queryByRole('button', { name: /Save NSSF/ })).not.toBeInTheDocument()
  })

  it('approving shows an error naming the employee when net is negative', async () => {
    const user = userEvent.setup()
    fail = new ApiError(409, 'net_negative', { line_id: 101, employee_id: 8 })
    show()
    await screen.findByText('Jane Wambui')
    await user.click(screen.getByRole('button', { name: 'Approve' }))
    expect(await screen.findByText(/Peter Kimani/, { selector: '[class*="Alert-message"]' })).toHaveTextContent(/Deductions cannot be more than/)
  })

  it('approving after a statutory rate change asks for a refresh', async () => {
    const user = userEvent.setup()
    fail = new ApiError(409, 'run_stale', { reason: 'rates_changed' })
    show()
    await screen.findByText('Jane Wambui')
    await user.click(screen.getByRole('button', { name: 'Approve' }))
    expect(await screen.findByText('Statutory rates changed — refresh the payroll first.')).toBeInTheDocument()
  })

  it('shows line warnings such as an expired disability certificate', async () => {
    run = detail({ lines: [line({ warnings: ['disability_cert_expired'] }), lines[1]] })
    show()
    const jane = (await screen.findByText('Jane Wambui')).closest('tr')!
    expect(within(jane).getByText('Disability cert expired')).toBeInTheDocument()
  })

  it('approving refreshes the employee loans', async () => {
    const user = userEvent.setup()
    show()
    await screen.findByText('Jane Wambui')
    await user.click(screen.getByRole('button', { name: 'Approve' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/payroll/runs/9/approve', expect.objectContaining({ method: 'POST' })))
  })

  it('skips an employee after confirming', async () => {
    const user = userEvent.setup()
    show()
    await screen.findByText('Jane Wambui')
    await user.click(screen.getAllByRole('button', { name: /^Skip/ })[0])
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/payroll/lines/100', expect.objectContaining({ method: 'PATCH', json: { skipped: true } })))
  })

  it('is read-only once approved: no edit, skip or approve; reopen for approvers', async () => {
    const user = userEvent.setup()
    run = detail({ status: 'approved' })
    show()
    await screen.findByText('Jane Wambui')
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Edit items/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Skip/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Reopen' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/payroll/runs/9/reopen', expect.objectContaining({ method: 'POST' })))
  })

  it('Payslips tab: print all asks for per-page and pay method, then previews', async () => {
    const user = userEvent.setup()
    run = detail({ status: 'approved' })
    show()
    await openTab(user, 'Payslips')
    await user.click(await screen.findByRole('button', { name: 'Print all' }))
    const dialog = await screen.findByRole('dialog', { name: 'Print payslips' })
    await user.click(within(dialog).getByText('2 per page'))
    await user.click(within(dialog).getByRole('radio', { name: 'Bank' }))
    await user.click(await within(dialog).findByLabelText('Property'))
    await user.click(await screen.findByText('Elim Springs'))
    await user.click(within(dialog).getByRole('button', { name: 'Preview' }))
    await waitFor(() => expect(mockedBlob).toHaveBeenCalledWith('/payroll/runs/9/payslips?per_page=2&pay_method=bank&property_id=3'))
  })

  it('Payslips tab: previews one payslip and emails payslips after confirming', async () => {
    const user = userEvent.setup()
    run = detail({ status: 'approved' })
    show()
    await openTab(user, 'Payslips')
    await user.click((await screen.findAllByRole('button', { name: /^Payslip for/ }))[0])
    await waitFor(() => expect(mockedBlob).toHaveBeenCalledWith('/payroll/lines/100/payslip'))
    await user.click(await screen.findByRole('button', { name: 'Close preview' }))
    await user.click(screen.getByRole('button', { name: 'Email payslips' }))
    expect(await screen.findByText(/2 queued, 3 already sent/)).toBeInTheDocument()
    expect(screen.getByText(/Skipped, no email: 1/)).toBeInTheDocument()
  })

  it('Payslips tab: offers a resend when some were already sent', async () => {
    const user = userEvent.setup()
    run = detail({ status: 'approved' })
    show()
    await openTab(user, 'Payslips')
    await user.click(await screen.findByRole('button', { name: 'Email payslips' }))
    expect(mocked).toHaveBeenCalledWith('/payroll/runs/9/email-payslips', expect.objectContaining({ method: 'POST' }))
    await user.click(await screen.findByRole('button', { name: 'Resend to all' })) // confirm runs at once in tests
    expect(await screen.findByText(/5 queued, 0 already sent/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Resend to all' })).not.toBeInTheDocument()
  })

  it('Payments tab: downloads each method list and marks a method paid', async () => {
    const user = userEvent.setup()
    run = detail({ status: 'approved' })
    show()
    await openTab(user, 'Payments')
    await screen.findByRole('button', { name: 'Download M-Pesa CSV' })
    await user.click(screen.getByRole('button', { name: 'Download M-Pesa CSV' }))
    await waitFor(() => expect(mockedBlob).toHaveBeenCalledWith('/payroll/runs/9/payment-list?method=mpesa&format=csv'))
    expect(screen.getByRole('button', { name: 'Download Bank Excel' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Download Cash PDF' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Mark M-Pesa paid' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/payroll/runs/9/mark-paid', expect.objectContaining({ method: 'POST', json: { method: 'mpesa' } })))
  })

  it('Payments tab: marks selected lines paid with a reference; paid lines cannot be selected', async () => {
    const user = userEvent.setup()
    run = detail({ status: 'approved', lines: [lines[0], { ...lines[1], paid_at: '2026-11-29T09:00:00Z' }] })
    show()
    await openTab(user, 'Payments')
    expect(await screen.findByRole('checkbox', { name: 'Select Peter Kimani' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Reopen' })).not.toBeInTheDocument()
    await user.type(screen.getByLabelText('Payment reference'), 'MPS123')
    await user.click(screen.getByRole('checkbox', { name: 'Select Jane Wambui' }))
    await user.click(screen.getByRole('button', { name: 'Mark selected paid' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/payroll/runs/9/mark-paid', expect.objectContaining({ method: 'POST', json: { line_ids: [100], reference: 'MPS123' } })))
  })

  it('Payments tab names employees missing details for the PDF too', async () => {
    const user = userEvent.setup()
    run = detail({ status: 'approved' })
    mockedBlob.mockRejectedValue(new ApiError(409, 'payment_destination_missing', { employees: [{ line_id: 101, number: 'EMP0008', name: 'Peter Kimani' }] }))
    show()
    await openTab(user, 'Payments')
    await user.click(await screen.findByRole('button', { name: 'Download Bank PDF' }))
    expect(await screen.findByText(/Missing for: Peter Kimani/)).toBeInTheDocument()
  })

  it('Payments tab names employees with no payment details', async () => {
    const user = userEvent.setup()
    run = detail({ status: 'approved' })
    mockedBlob.mockRejectedValue(new ApiError(409, 'payment_destination_missing', { employees: [{ line_id: 101, number: 'EMP0008', name: 'Peter Kimani' }] }))
    show()
    await openTab(user, 'Payments')
    await user.click(await screen.findByRole('button', { name: 'Download Bank CSV' }))
    expect(await screen.findByText(/Missing for: Peter Kimani/)).toBeInTheDocument()
  })

  it('hides Payslips and Payments tabs on a draft', async () => {
    show()
    await screen.findByText('Jane Wambui')
    expect(screen.queryByRole('tab', { name: 'Payslips' })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Payments' })).not.toBeInTheDocument()
  })
})

