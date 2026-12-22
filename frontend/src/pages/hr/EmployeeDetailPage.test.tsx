import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { Employee, EmployeeLoan, EmployeePay, MeOut, RecurringItem } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { EmployeeDetailPage } from './EmployeeDetailPage'

let current: MeOut
let permissions: string[] = []
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))
vi.mock('../../dates', async (orig) => ({ ...(await orig<typeof import('../../dates')>()), todayISO: () => '2026-12-22' }))

const mocked = vi.mocked(api)

const employee: Employee = {
  id: 7, number: 'EMP0007', full_name: 'Jane Wambui', id_number: '12345678', kra_pin: 'A123456789Z', nssf_number: null, sha_number: null,
  phone: '0712000000', email: 'jane@example.com', date_of_birth: null, gender: null, job_title: 'Caretaker', department: null, property_id: null,
  employment_type: 'permanent', start_date: '2026-01-01', end_date: null, exit_reason: null, status: 'active',
  disability_exempt: false, disability_cert_number: null, disability_cert_expiry: null, secondary_employment: false,
  pay_method: 'mpesa', mpesa_number: null, bank_name: null, bank_branch: null, bank_account_number: null, bank_account_name: null,
  mpesa_destination: '0712000000', basic: '45000.00', pay_basis: 'gross', user_id: null,
}
const pay: EmployeePay[] = [{ id: 1, employee_id: 7, effective_from: '2026-01-01', pay_basis: 'gross', amount: '45000.00', grade_id: null, step: null, reason: 'Hired' }]
const items: RecurringItem[] = [{ id: 4, employee_id: 7, kind: 'earning', name: 'House allowance', amount: '5000.00', taxable: true, reduces_taxable: false, relief_type: null, from_month: '2026-01-01', to_month: null }]
const loans: EmployeeLoan[] = [{ id: 9, employee_id: 7, kind: 'loan', principal: '60000.00', instalment: '10000.00', opening_recovered: '0.00', start_month: '2026-06-01', status: 'active', notes: null, recovered: '30000.00', balance: '30000.00' }]

const users = [
  { id: 20, full_name: 'Amina Admin', email: 'amina@example.com', employee_id: null },
  { id: 21, full_name: 'Jane Wambui', email: 'jane@example.com', employee_id: null },
  { id: 22, full_name: 'Otieno Taken', email: 'otieno@example.com', employee_id: 99 },
]
let current7: Employee = employee
beforeEach(() => {
  current7 = employee
  current = makeMe()
  permissions = []
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/roles/mine') return { permissions }
    if (path === '/hr/employees/7') return current7
    if (path === '/hr/employees/7/pay') return pay
    if (path === '/hr/employees/7/items') return items
    if (path === '/hr/employees/7/loans') return loans
    if (path === '/hr/grades') return []
    if (path === '/hr/users') return users
    if (path === '/hr/employees/7/user') return { ...current7, user_id: 21 }
    if (path === '/properties') return []
    if (path === '/properties?include_archived=true') return [{ id: 3, name: 'Old Court' }]
    if (path === '/hr/items/4') return { ...items[0], to_month: '2026-11-01' }
    throw new Error(`unexpected ${path}`)
  })
})

const show = () =>
  renderPage(
    <Routes>
      <Route path="/hr/employees/:id" element={<EmployeeDetailPage />} />
    </Routes>,
    '/hr/employees/7',
  )

describe('EmployeeDetailPage', () => {
  it('shows the employee with Details, Pay, Items and Loans tabs', async () => {
    show()
    expect(await screen.findByRole('heading', { name: 'Jane Wambui' })).toBeInTheDocument()
    for (const t of ['Details', 'Pay', 'Items', 'Loans']) expect(screen.getByRole('tab', { name: t })).toBeInTheDocument()
    expect(screen.getAllByText('EMP0007').length).toBeGreaterThan(0)
  })

  it('hides the Pay, Items and Loans tabs without payroll.view', async () => {
    current = makeMe('company_staff')
    permissions = ['hr.view']
    show()
    expect(await screen.findByRole('heading', { name: 'Jane Wambui' })).toBeInTheDocument()
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/roles/mine'))
    expect(screen.getByRole('tab', { name: 'Details' })).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Pay' })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Loans' })).not.toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/hr/employees/7/pay')
  })

  it('editing only the job title sends just that field', async () => {
    const user = userEvent.setup()
    current7 = { ...employee, pay_method: 'bank', mpesa_number: '0799000111', bank_name: 'KCB' }
    show()
    await user.click(await screen.findByRole('button', { name: /edit details/i }))
    const title = await screen.findByLabelText(/job title/i)
    await user.clear(title)
    await user.type(title, 'Head caretaker')
    await user.click(screen.getByRole('button', { name: 'Save employee' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/hr/employees/7', { method: 'PATCH', json: { job_title: 'Head caretaker' } }))
  })

  it('keeps an archived property (not sent) and labels it', async () => {
    const user = userEvent.setup()
    current7 = { ...employee, property_id: 3 }
    show()
    await user.click(await screen.findByRole('button', { name: /edit details/i }))
    expect(await screen.findByDisplayValue('Old Court (archived)')).toBeInTheDocument()
    const title = screen.getByLabelText(/job title/i)
    await user.type(title, ' II')
    await user.click(screen.getByRole('button', { name: 'Save employee' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/hr/employees/7', { method: 'PATCH', json: { job_title: 'Caretaker II' } }))
  })

  it('Pay tab lists the pay history without KSh in the cells', async () => {
    const user = userEvent.setup()
    show()
    await user.click(await screen.findByRole('tab', { name: 'Pay' }))
    const row = (await screen.findByText('Hired')).closest('tr')!
    expect(within(row).getByText('45,000.00')).toBeInTheDocument()
    expect(within(row).getByText('Gross')).toBeInTheDocument()
  })

  it('Items tab lists recurring items', async () => {
    const user = userEvent.setup()
    show()
    await user.click(await screen.findByRole('tab', { name: 'Items' }))
    const row = (await screen.findByText('House allowance')).closest('tr')!
    expect(within(row).getByText('5,000.00')).toBeInTheDocument()
  })

  it('Items tab ends an item from a month instead of removing it', async () => {
    const user = userEvent.setup()
    show()
    await user.click(await screen.findByRole('tab', { name: 'Items' }))
    await user.click(await screen.findByRole('button', { name: 'End House allowance' }))
    const dialog = await screen.findByRole('dialog', { name: 'End House allowance' })
    expect(within(dialog).getByLabelText(/Last month paid/)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'End item' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/hr/items/4', { method: 'PATCH', json: { to_month: expect.stringMatching(/^\d{4}-\d{2}-01$/) } }),
    )
  })

  it('Loans tab shows recovered and balance', async () => {
    const user = userEvent.setup()
    show()
    await user.click(await screen.findByRole('tab', { name: 'Loans' }))
    const row = (await screen.findByText('Loan')).closest('tr')!
    expect(within(row).getByText('60,000.00')).toBeInTheDocument()
    expect(within(row).getAllByText('30,000.00')).toHaveLength(2) // recovered and balance
    expect(within(row).getByRole('button', { name: /write off/i })).toBeInTheDocument()
  })
  it('links a login to the employee after confirming', async () => {
    const user = userEvent.setup()
    show()
    expect(await screen.findByText('Not linked')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Link login' }))
    const dialog = await screen.findByRole('dialog', { name: /login for jane wambui/i })
    await user.click(screen.getByRole('combobox', { name: 'User' }))
    expect(await screen.findByRole('option', { name: /otieno taken/i, hidden: true })).toHaveAttribute('data-combobox-disabled', 'true')
    await user.click(screen.getByRole('option', { name: /jane wambui \(jane@example.com\)/i, hidden: true }))
    await user.click(within(dialog).getByRole('button', { name: 'Link login' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/hr/employees/7/user', { method: 'PUT', json: { user_id: 21 } }))
  })

  it('names the linked login and offers to unlink it', async () => {
    const user = userEvent.setup()
    current7 = { ...employee, user_id: 21 }
    show()
    expect(await screen.findByText('Jane Wambui (jane@example.com)')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Change login' }))
    await user.click(await screen.findByRole('button', { name: 'Unlink' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/hr/employees/7/user', { method: 'PUT', json: { user_id: null } }))
  })
  it('a pay change made mid-month is sent as the first of that month', async () => {
    const user = userEvent.setup()
    show()
    await user.click(await screen.findByRole('tab', { name: 'Pay' }))
    await user.click(await screen.findByRole('button', { name: 'Change pay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Change pay' })
    expect(within(dialog).getByLabelText(/from month/i)).toHaveValue('Dec 2026')
    const amount = within(dialog).getByLabelText(/amount/i)
    await user.clear(amount)
    await user.type(amount, '50,000')
    await user.click(within(dialog).getByRole('button', { name: 'Save pay change' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/hr/employees/7/pay', {
        method: 'POST',
        json: { effective_from: '2026-12-01', pay_basis: 'gross', amount: '50000.00', grade_id: null, step: null, reason: null },
      }),
    )
  })
  it('warns that a change for a month that already has pay replaces it', async () => {
    const user = userEvent.setup()
    show()
    await user.click(await screen.findByRole('tab', { name: 'Pay' }))
    await user.click(await screen.findByRole('button', { name: 'Change pay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Change pay' })
    expect(within(dialog).queryByText(/already has a pay entry/)).not.toBeInTheDocument()
    const from = within(dialog).getByLabelText(/from month/i)
    await user.clear(from)
    await user.type(from, 'Jan 2026')
    await user.tab()
    expect(await within(dialog).findByText(/January 2026 already has a pay entry/)).toBeInTheDocument()
  })
})
