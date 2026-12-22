import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import type { Expense, ExpenseCategory, MeOut, Property, Unit } from '../../api/types'
import { todayISO } from '../../dates'
import { makeMe, renderPage } from '../../test/render'
import { ExpensesTab } from './ExpensesTab'
import { thisMonth } from './expenses'

let current: MeOut
let permissions: string[] = []
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))

const mocked = vi.mocked(api)

/** Open a Select and pick an option from its own listbox (several Selects share option names). */
async function pick(user: ReturnType<typeof userEvent.setup>, combobox: HTMLElement, name: string) {
  await user.click(combobox)
  await waitFor(() => expect(combobox).toHaveAttribute('aria-controls'))
  const listbox = document.getElementById(combobox.getAttribute('aria-controls')!)!
  await user.click(within(listbox).getByRole('option', { name, hidden: true }))
}

const exp = (o: Partial<Expense>): Expense => ({
  id: 5, expense_date: '2026-12-03', category: 'repairs', description: 'Cement for the wall', amount: '12500.00', property_id: 1, unit_id: null,
  maintenance_request_id: null, payee: 'Hardware Ltd', status: 'unpaid', paid_on: null, pay_method: null, reference: null, receipt_name: null,
  voided_at: null, void_reason: null, created_by: 1, created_at: '2026-12-03T09:00:00', property_name: 'Elim Springs', unit_label: null,
  request_title: null, has_receipt: false, voided: false, ...o,
})
const list = {
  rows: [
    exp({}),
    exp({ id: 6, description: 'Office tea', category: 'office', amount: '2000.00', property_id: null, property_name: null, payee: null, status: 'paid', paid_on: '2026-12-04', pay_method: 'cash', has_receipt: true, receipt_name: 'tea.pdf' }),
  ],
  total: '14500.00',
  paid_total: '2000.00',
  unpaid_total: '12500.00',
}
const categories: ExpenseCategory[] = [
  { code: 'repairs', label: 'Repairs', cash_only: false },
  { code: 'office', label: 'Office', cash_only: false },
  { code: 'statutory_remittance', label: 'Statutory remittance (PAYE, NSSF, SHIF, Housing Levy)', cash_only: true },
]
const properties = [{ id: 1, name: 'Elim Springs' }] as Property[]
const units = [{ id: 4, label: 'B2', is_active: true, tenant_name: null }] as Unit[]

beforeEach(() => {
  current = makeMe()
  permissions = []
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/roles/mine') return { permissions }
    if (path === '/expenses/categories') return categories
    if (path.startsWith('/expenses') && init?.method) return exp({ id: 9 })
    if (path.startsWith('/expenses')) return list
    if (path === '/properties') return properties
    if (path === '/properties/1/units') return units
    throw new Error(`unexpected ${path}`)
  })
})

const writes = () => mocked.mock.calls.filter(([, init]) => (init as { method?: string } | undefined)?.method)

async function openAddForm(user: ReturnType<typeof userEvent.setup>) {
  renderPage(<ExpensesTab />)
  await screen.findByRole('table', { name: 'Expenses' })
  await user.click(screen.getByRole('button', { name: 'Add expense' }))
  return screen.findByRole('dialog', { name: 'Add expense' })
}

async function fillBasics(user: ReturnType<typeof userEvent.setup>, dialog: HTMLElement) {
  await pick(user, within(dialog).getByRole('combobox', { name: /Category/ }), 'Repairs')
  await user.type(within(dialog).getByRole('textbox', { name: /Description/ }), 'Replacement tap')
  await user.type(within(dialog).getByRole('textbox', { name: /Amount/ }), '12,500')
}

describe('ExpensesTab', () => {
  it('lists rows under the nine column headers with the three totals', async () => {
    renderPage(<ExpensesTab />)
    const table = await screen.findByRole('table', { name: 'Expenses' })
    for (const h of ['#', 'Date', 'Category', 'Description', 'Property', 'Payee', 'Amount', 'Status', 'Paid on'])
      expect(within(table).getByRole('columnheader', { name: h })).toBeInTheDocument()
    const first = within(table).getByText('Cement for the wall').closest('tr')!
    expect(within(first).getByText('1')).toBeInTheDocument()
    expect(within(first).getByText('Repairs')).toBeInTheDocument()
    expect(within(first).getByText('Elim Springs')).toBeInTheDocument()
    expect(within(first).getByText('12,500.00')).toBeInTheDocument()
    expect(first).not.toHaveTextContent('KSh')
    expect(within(first).getByText('Not yet paid')).toBeInTheDocument()
    const second = within(table).getByText('Office tea').closest('tr')!
    expect(within(second).getByText('Whole company')).toBeInTheDocument()
    expect(within(second).getByText('Paid')).toBeInTheDocument()
    expect(within(second).getByText('4 Dec 2026')).toBeInTheDocument()
    const totals = screen.getByLabelText('Expense totals')
    expect(totals).toHaveTextContent('Total KSh 14,500.00')
    expect(totals).toHaveTextContent('Paid KSh 2,000.00')
    expect(totals).toHaveTextContent('Not yet paid KSh 12,500.00')
    const { from, to } = thisMonth()
    expect(mocked).toHaveBeenCalledWith(`/expenses?date_from=${from}&date_to=${to}`)
  })

  it('adds an unpaid expense with the amount typed as 12,500 and no paid fields', async () => {
    const user = userEvent.setup()
    const dialog = await openAddForm(user)
    await fillBasics(user, dialog)
    await user.click(within(dialog).getByRole('button', { name: 'Add expense' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/expenses', {
        method: 'POST',
        json: { expense_date: todayISO(), category: 'repairs', description: 'Replacement tap', amount: '12500.00', property_id: null, unit_id: null, maintenance_request_id: null, payee: null, status: 'unpaid' },
      }),
    )
    expect(await screen.findByText('Expense added')).toBeInTheDocument()
  })

  it('needs Paid on once Paid is switched on', async () => {
    const user = userEvent.setup()
    const dialog = await openAddForm(user)
    await fillBasics(user, dialog)
    await user.click(within(dialog).getByRole('switch', { name: /^Paid/ }))
    await user.clear(within(dialog).getByRole('textbox', { name: /Paid on/ }))
    await user.click(within(dialog).getByRole('button', { name: 'Add expense' }))
    expect(await within(dialog).findByText('Enter the date it was paid')).toBeInTheDocument()
    expect(writes()).toHaveLength(0)
  })

  it('posts status paid with paid_on and pay_method when Paid is on', async () => {
    const user = userEvent.setup()
    const dialog = await openAddForm(user)
    await fillBasics(user, dialog)
    await user.click(within(dialog).getByRole('switch', { name: /^Paid/ }))
    expect(within(dialog).getByRole('textbox', { name: /Paid on/ })).toBeInTheDocument()
    await pick(user, within(dialog).getByRole('combobox', { name: 'Paid by' }), 'Cash')
    await user.type(within(dialog).getByRole('textbox', { name: 'Reference' }), 'RCPT-9')
    await user.click(within(dialog).getByRole('button', { name: 'Add expense' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/expenses', {
        method: 'POST',
        json: expect.objectContaining({ status: 'paid', paid_on: todayISO(), pay_method: 'cash', reference: 'RCPT-9', amount: '12500.00' }),
      }),
    )
  })

  it('shows the remittance note only for the cash-only category', async () => {
    const user = userEvent.setup()
    const dialog = await openAddForm(user)
    const note = 'Counts in the cashflow only. It is already part of payroll cost in the profit and loss.'
    expect(within(dialog).queryByText(note)).not.toBeInTheDocument()
    await pick(user, within(dialog).getByRole('combobox', { name: /Category/ }), 'Statutory remittance (PAYE, NSSF, SHIF, Housing Levy)')
    expect(within(dialog).getByText(note)).toBeInTheDocument()
    await pick(user, within(dialog).getByRole('combobox', { name: /Category/ }), 'Office')
    expect(within(dialog).queryByText(note)).not.toBeInTheDocument()
  })

  it('offers only the units of the chosen property', async () => {
    const user = userEvent.setup()
    const dialog = await openAddForm(user)
    expect(within(dialog).getByRole('combobox', { name: 'Unit' })).toBeDisabled()
    await pick(user, within(dialog).getByRole('combobox', { name: 'Property' }), 'Elim Springs')
    await pick(user, within(dialog).getByRole('combobox', { name: 'Unit' }), 'B2')
    await fillBasics(user, dialog)
    await user.click(within(dialog).getByRole('button', { name: 'Add expense' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/expenses', { method: 'POST', json: expect.objectContaining({ property_id: 1, unit_id: 4 }) }))
  })

  it('uploads the receipt after saving the expense', async () => {
    const user = userEvent.setup()
    const dialog = await openAddForm(user)
    await fillBasics(user, dialog)
    await user.upload(dialog.querySelector('input[type="file"]') as HTMLInputElement, new File(['%PDF-1.4'], 'tap.pdf', { type: 'application/pdf' }))
    await user.click(within(dialog).getByRole('button', { name: 'Add expense' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/expenses/9/receipt', { method: 'PUT', body: expect.any(FormData) }))
    const body = mocked.mock.calls.find(([p]) => p === '/expenses/9/receipt')![1] as { body: FormData }
    expect((body.body.get('file') as File).name).toBe('tap.pdf')
  })

  it('tells the user when the expense is saved but the receipt upload fails, and refreshes the list', async () => {
    const user = userEvent.setup()
    const base = mocked.getMockImplementation()!
    mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (path === '/expenses/9/receipt') throw new ApiError(415, 'receipt_type')
      return base(path, init as never)
    })
    const dialog = await openAddForm(user)
    await fillBasics(user, dialog)
    await user.upload(dialog.querySelector('input[type="file"]') as HTMLInputElement, new File(['x'], 'tap.pdf', { type: 'application/pdf' }))
    const listCalls = () => mocked.mock.calls.filter(([p]) => String(p).startsWith('/expenses?')).length
    const before = listCalls()
    await user.click(within(dialog).getByRole('button', { name: 'Add expense' }))
    expect(await screen.findByText('Expense saved, but the receipt was not uploaded. Upload the receipt as a PDF, PNG or JPEG file.')).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/expenses', expect.objectContaining({ method: 'POST' }))
    await waitFor(() => expect(listCalls()).toBeGreaterThan(before))
  })

  it('refuses a 5 MB receipt in the form and posts nothing', async () => {
    const user = userEvent.setup()
    const dialog = await openAddForm(user)
    await fillBasics(user, dialog)
    await user.upload(dialog.querySelector('input[type="file"]') as HTMLInputElement, new File([new ArrayBuffer(5 * 1024 * 1024)], 'big.pdf', { type: 'application/pdf' }))
    expect(await within(dialog).findByText('The receipt must be 4 MB or smaller')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Add expense' }))
    expect(within(dialog).getByText('The receipt must be 4 MB or smaller')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Add this expense?' })).not.toBeInTheDocument()
    expect(writes()).toHaveLength(0)
  })

  it('edits an expense sending only the changed fields', async () => {
    const user = userEvent.setup()
    renderPage(<ExpensesTab />)
    await screen.findByRole('table', { name: 'Expenses' })
    await user.click(screen.getByRole('button', { name: 'Edit Cement for the wall' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit expense' })
    const amount = within(dialog).getByRole('textbox', { name: /Amount/ })
    expect(amount).toHaveValue('12500.00')
    await user.clear(amount)
    await user.type(amount, '13,000')
    await user.click(within(dialog).getByRole('button', { name: 'Save expense' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/expenses/5', { method: 'PATCH', json: { amount: '13000.00' } }))
  })

  it('marks an unpaid expense paid with POST /expenses/5/pay', async () => {
    const user = userEvent.setup()
    renderPage(<ExpensesTab />)
    await screen.findByRole('table', { name: 'Expenses' })
    expect(screen.queryByRole('button', { name: 'Mark Office tea paid' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Mark Cement for the wall paid' }))
    const dialog = await screen.findByRole('dialog', { name: 'Mark as paid' })
    await user.click(within(dialog).getByRole('button', { name: 'Save payment' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/expenses/5/pay', { method: 'POST', json: { paid_on: todayISO(), pay_method: 'mpesa', reference: null } }))
  })

  it('voids with a reason', async () => {
    const user = userEvent.setup()
    renderPage(<ExpensesTab />)
    await screen.findByRole('table', { name: 'Expenses' })
    await user.click(screen.getByRole('button', { name: 'Void Cement for the wall' }))
    const dialog = await screen.findByRole('dialog', { name: 'Void expense' })
    await user.click(within(dialog).getByRole('button', { name: 'Void' }))
    expect(await within(dialog).findByText('Give a reason')).toBeInTheDocument()
    expect(writes()).toHaveLength(0)
    await user.type(within(dialog).getByRole('textbox', { name: /Reason/ }), 'Entered twice')
    await user.click(within(dialog).getByRole('button', { name: 'Void' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/expenses/5/void', { method: 'POST', json: { reason: 'Entered twice' } }))
  })

  it('filters by property, category and state', async () => {
    const user = userEvent.setup()
    renderPage(<ExpensesTab />)
    await screen.findByRole('table', { name: 'Expenses' })
    await pick(user, screen.getByRole('combobox', { name: 'Property' }), 'Elim Springs')
    await pick(user, screen.getByRole('combobox', { name: 'Category' }), 'Office')
    await user.click(screen.getByLabelText('Voided'))
    const { from, to } = thisMonth()
    await waitFor(() => expect(mocked).toHaveBeenCalledWith(`/expenses?date_from=${from}&date_to=${to}&property_id=1&category=office&state=voided`))
  })

  it('has no Add expense button and no row actions without expenses.manage', async () => {
    current = makeMe('company_staff')
    permissions = ['expenses.view']
    renderPage(<ExpensesTab />)
    const table = await screen.findByRole('table', { name: 'Expenses' })
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/roles/mine'))
    expect(screen.queryByRole('button', { name: 'Add expense' })).not.toBeInTheDocument()
    for (const name of [/^Edit /, /^Mark .* paid$/, /^Void /]) expect(within(table).queryByRole('button', { name })).not.toBeInTheDocument()
    expect(within(table).getByRole('button', { name: 'View receipt for Office tea' })).toBeInTheDocument()
  })
})
