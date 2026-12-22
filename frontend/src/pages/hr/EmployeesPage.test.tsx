import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import type { Employee, MeOut, Property } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { EmployeesPage } from './EmployeesPage'

let current: MeOut
let permissions: string[] = []
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))

const mocked = vi.mocked(api)

const emp = (o: Partial<Employee>): Employee => ({
  id: 1, number: 'EMP0001', full_name: 'Jane Wambui', id_number: null, kra_pin: null, nssf_number: null, sha_number: null,
  phone: '0712000000', email: null, date_of_birth: null, gender: null, job_title: 'Caretaker', department: null, property_id: 3,
  employment_type: 'permanent', start_date: '2026-01-01', end_date: null, exit_reason: null, status: 'active',
  disability_exempt: false, disability_cert_number: null, disability_cert_expiry: null, secondary_employment: false,
  pay_method: 'mpesa', mpesa_number: null, bank_name: null, bank_branch: null, bank_account_number: null, bank_account_name: null,
  mpesa_destination: '0712000000', basic: '45000.00', pay_basis: 'gross', user_id: null, ...o,
})
const rows = [
  emp({}),
  emp({ id: 2, number: 'EMP0002', full_name: 'Peter Kimani', job_title: null, property_id: null, pay_method: 'bank', status: 'exited', basic: '30000.00' }),
]
const properties = [{ id: 3, name: 'Elim Springs' }] as Property[]

beforeEach(() => {
  current = makeMe()
  permissions = []
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/roles/mine') return { permissions }
    if (path.startsWith('/hr/employees')) return rows
    if (path === '/properties') return properties
    throw new Error(`unexpected ${path}`)
  })
})

describe('EmployeesPage', () => {
  it('lists numbered rows with number, name, job title, property, pay method, status and basic', async () => {
    renderPage(<EmployeesPage />)
    const link = await screen.findByRole('link', { name: 'Jane Wambui' })
    expect(link).toHaveAttribute('href', '/hr/employees/1')
    for (const h of ['#', 'Number', 'Name', 'Job title', 'Property', 'Pay method', 'Status', 'Basic'])
      expect(screen.getByRole('columnheader', { name: h })).toBeInTheDocument()
    const jane = link.closest('tr')!
    expect(within(jane).getByText('1')).toBeInTheDocument()
    expect(within(jane).getByText('EMP0001')).toBeInTheDocument()
    expect(within(jane).getByText('Caretaker')).toBeInTheDocument()
    expect(await within(jane).findByText('Elim Springs')).toBeInTheDocument()
    expect(within(jane).getByText('M-Pesa')).toBeInTheDocument()
    expect(within(jane).getByText('Active')).toBeInTheDocument()
    expect(within(jane).getByText('45,000.00')).toBeInTheDocument()
    const peter = screen.getByRole('link', { name: 'Peter Kimani' }).closest('tr')!
    expect(within(peter).getByText('Bank')).toBeInTheDocument()
    expect(within(peter).getByText('Exited')).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/hr/employees?status=active')
  })

  it('hides Basic and Add employee from staff without payroll.view and hr.manage', async () => {
    current = makeMe('company_staff')
    permissions = ['hr.view']
    renderPage(<EmployeesPage />)
    await screen.findByRole('link', { name: 'Jane Wambui' })
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/roles/mine'))
    expect(screen.queryByRole('columnheader', { name: 'Basic' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add employee' })).not.toBeInTheDocument()
  })

  it('adds an employee after confirming', async () => {
    const user = userEvent.setup()
    renderPage(<EmployeesPage />)
    await screen.findByRole('link', { name: 'Jane Wambui' })
    await user.click(screen.getByRole('button', { name: 'Add employee' }))
    await user.type(await screen.findByLabelText(/full name/i), 'Mary Atieno')
    await user.type(screen.getByLabelText(/job title/i), 'Cleaner')
    await user.type(screen.getByLabelText(/^phone/i), '0722111222')
    await user.click(screen.getByRole('button', { name: 'Save employee' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith(
        '/hr/employees',
        expect.objectContaining({
          method: 'POST',
          json: expect.objectContaining({ full_name: 'Mary Atieno', job_title: 'Cleaner', phone: '0722111222', pay_method: 'mpesa', employment_type: 'permanent', kra_pin: null }),
        }),
      ),
    )
  })

  it('sends the monthly pay with a new employee', async () => {
    const user = userEvent.setup()
    renderPage(<EmployeesPage />)
    await screen.findByRole('link', { name: 'Jane Wambui' })
    await user.click(screen.getByRole('button', { name: 'Add employee' }))
    await user.type(await screen.findByLabelText(/full name/i), 'Mary Atieno')
    await user.type(screen.getByLabelText(/monthly pay/i), '25,000')
    await user.click(screen.getByRole('button', { name: 'Save employee' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith(
        '/hr/employees',
        expect.objectContaining({ method: 'POST', json: expect.objectContaining({ full_name: 'Mary Atieno', starting_pay: { pay_basis: 'gross', amount: '25000.00' } }) }),
      ),
    )
  })

  it('omits starting pay when the amount is left blank', async () => {
    const user = userEvent.setup()
    renderPage(<EmployeesPage />)
    await screen.findByRole('link', { name: 'Jane Wambui' })
    await user.click(screen.getByRole('button', { name: 'Add employee' }))
    await user.type(await screen.findByLabelText(/full name/i), 'Mary Atieno')
    await user.click(screen.getByRole('button', { name: 'Save employee' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/hr/employees', expect.objectContaining({ method: 'POST' })))
    const call = mocked.mock.calls.find(([p, i]) => p === '/hr/employees' && (i as { method?: string })?.method === 'POST')!
    expect((call[1] as { json: Record<string, unknown> }).json).not.toHaveProperty('starting_pay')
  })

  it('rejects a monthly pay that is not an amount', async () => {
    const user = userEvent.setup()
    renderPage(<EmployeesPage />)
    await screen.findByRole('link', { name: 'Jane Wambui' })
    await user.click(screen.getByRole('button', { name: 'Add employee' }))
    await user.type(await screen.findByLabelText(/full name/i), 'Mary Atieno')
    await user.type(screen.getByLabelText(/monthly pay/i), 'abc')
    await user.click(screen.getByRole('button', { name: 'Save employee' }))
    expect(await screen.findByText('Enter an amount above zero, or leave it blank')).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/hr/employees', expect.objectContaining({ method: 'POST' }))
  })

  it('shows the server message beside the KRA PIN field', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (path === '/roles/mine') return { permissions }
      if (path === '/hr/employees' && init?.method === 'POST') throw new ApiError(422, 'invalid_kra_pin')
      if (path.startsWith('/hr/employees')) return rows
      return properties
    })
    renderPage(<EmployeesPage />)
    await screen.findByRole('link', { name: 'Jane Wambui' })
    await user.click(screen.getByRole('button', { name: 'Add employee' }))
    await user.type(await screen.findByLabelText(/full name/i), 'Mary Atieno')
    await user.type(screen.getByLabelText(/kra pin/i), 'bad')
    await user.click(screen.getByRole('button', { name: 'Save employee' }))
    expect(await screen.findByText(/KRA PIN/, { selector: '[class*="InputWrapper-error"]' })).toBeInTheDocument()
  })
})
