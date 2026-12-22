import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { MaintenanceRequest, MeOut, Property, Unit } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { MaintenancePage } from './MaintenancePage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
let current: MeOut
let permissions: string[] = []
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))

const mocked = vi.mocked(api)

/** Open a Select and pick an option from its own listbox (several Selects share option names). */
async function pick(user: ReturnType<typeof userEvent.setup>, combobox: HTMLElement, name: string) {
  await user.click(combobox)
  await waitFor(() => expect(combobox).toHaveAttribute('aria-controls'))
  const listbox = document.getElementById(combobox.getAttribute('aria-controls')!)!
  await user.click(within(listbox).getByRole('option', { name, hidden: true }))
}
const row: MaintenanceRequest = {
  id: 3, property_id: 1, property_name: 'Elim Springs', unit_id: 4, unit_label: 'B2', tenancy_id: 31, tenant_name: 'Mary Wanjiru', kind: 'maintenance',
  category: 'plumbing', priority: 'high', title: 'Kitchen sink leaking', description: 'Water under the sink since Monday', status: 'open', assigned_to: null, assigned_email: null, assignee_notified_at: null, unseen_update: false,
  resolution_note: null, reported_by_user_id: null, reported_via: 'portal', created_at: '2026-12-01T09:00:00', updated_at: '2026-12-01T09:00:00',
  resolved_at: null, age_days: 5,
}
const properties = [{ id: 1, name: 'Elim Springs' }] as Property[]
const units = [{ id: 4, label: 'B2', is_active: true, tenant_name: 'Mary Wanjiru' }, { id: 5, label: 'B3', is_active: true, tenant_name: null }] as Unit[]

const cost = {
  id: 7, expense_date: '2026-12-02', category: 'repairs', description: 'New trap', amount: '1500.00', property_id: 1, unit_id: 4, maintenance_request_id: 3, payee: null,
  status: 'paid', paid_on: '2026-12-02', pay_method: 'cash', reference: null, receipt_name: null, voided_at: null, void_reason: null, created_by: 1,
  created_at: '2026-12-02T09:00:00', property_name: 'Elim Springs', unit_label: 'B2', request_title: null, has_receipt: false, voided: false,
}

beforeEach(() => {
  current = makeMe()
  permissions = []
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/roles/mine') return { permissions }
    if (path === '/expenses/categories') return [{ code: 'repairs', label: 'Repairs', cash_only: false }]
    if (path.startsWith('/expenses?maintenance_request_id=3')) return { rows: [cost, { ...cost, id: 8, description: 'Plumber visit', amount: '2500.00', status: 'unpaid', paid_on: null }], total: '4000.00', paid_total: '1500.00', unpaid_total: '2500.00' }
    if (path.startsWith('/expenses')) return { rows: [cost], total: '1500.00', paid_total: '1500.00', unpaid_total: '0.00' }
    if (init?.method === 'POST' || init?.method === 'PATCH') return row
    if (path.startsWith('/maintenance')) return [row]
    if (path === '/properties') return properties
    if (path === '/properties/1/units') return units
    throw new Error(`unexpected ${path}`)
  })
})

describe('MaintenancePage', () => {
  it('lists requests and filters by status, property and kind', async () => {
    const user = userEvent.setup()
    renderPage(<MaintenancePage />)
    const table = await screen.findByRole('table', { name: 'Maintenance requests' })
    expect(table).toHaveTextContent('Kitchen sink leaking')
    expect(within(table).getByRole('cell', { name: 'B2, Elim Springs' })).toBeInTheDocument()
    expect(within(table).getByRole('cell', { name: 'Mary Wanjiru' })).toBeInTheDocument()
    expect(table).toHaveTextContent('High')
    expect(table).toHaveTextContent('5 days')
    expect(mocked).toHaveBeenCalledWith('/maintenance')
    await pick(user, screen.getByRole('combobox', { name: 'Status' }), 'Open')
    await pick(user, screen.getByRole('combobox', { name: 'Property' }), 'Elim Springs')
    await pick(user, screen.getByRole('combobox', { name: 'Kind' }), 'Complaint')
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/maintenance?status=open&property_id=1&kind=complaint'))
  })

  it('logs a new request with POST /maintenance', async () => {
    const user = userEvent.setup()
    renderPage(<MaintenancePage />)
    await screen.findByRole('table', { name: 'Maintenance requests' })
    await user.click(screen.getByRole('button', { name: 'New request' }))
    const dialog = await screen.findByRole('dialog', { name: 'New request' })
    await pick(user, within(dialog).getByRole('combobox', { name: 'Property' }), 'Elim Springs')
    await pick(user, within(dialog).getByRole('combobox', { name: 'Unit' }), 'B3')
    await pick(user, within(dialog).getByRole('combobox', { name: 'Priority' }), 'Urgent')
    await user.type(within(dialog).getByRole('textbox', { name: 'Title' }), 'Gate lock broken')
    await user.type(within(dialog).getByRole('textbox', { name: 'Description' }), 'The main gate lock will not close')
    await user.click(within(dialog).getByRole('button', { name: 'Log request' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/maintenance', {
        method: 'POST',
        json: { property_id: 1, unit_id: 5, kind: 'maintenance', category: 'plumbing', priority: 'urgent', title: 'Gate lock broken', description: 'The main gate lock will not close' },
      }),
    )
  })

  it('updates status, assignee and resolution note with PATCH', async () => {
    const user = userEvent.setup()
    renderPage(<MaintenancePage />)
    await screen.findByRole('table', { name: 'Maintenance requests' })
    await user.click(screen.getByRole('button', { name: 'Update Kitchen sink leaking' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kitchen sink leaking' })
    expect(dialog).toHaveTextContent('Water under the sink since Monday')
    await pick(user, within(dialog).getByRole('combobox', { name: 'Status' }), 'Resolved')
    await user.type(within(dialog).getByRole('textbox', { name: 'Assigned to' }), 'Joe Plumber')
    await user.type(within(dialog).getByRole('textbox', { name: 'Resolution note' }), 'Replaced the trap')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/maintenance/3', {
        method: 'PATCH',
        json: { status: 'resolved', priority: 'high', assigned_to: 'Joe Plumber', assigned_email: null, resolution_note: 'Replaced the trap' },
      }),
    )
  })

  it('emails the request to the responsible person when asked to', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (init?.method === 'PATCH') return { ...row, assigned_to: 'Joe Plumber', assigned_email: 'joe@plumber.co.ke' }
      if (path.startsWith('/maintenance')) return [row]
      return properties
    })
    renderPage(<MaintenancePage />)
    await screen.findByRole('table', { name: 'Maintenance requests' })
    await user.click(screen.getByRole('button', { name: 'Update Kitchen sink leaking' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kitchen sink leaking' })
    await user.type(within(dialog).getByRole('textbox', { name: 'Assigned to' }), 'Joe Plumber')
    await user.click(within(dialog).getByRole('checkbox', { name: /Email this request to the responsible person/ }))
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(await within(dialog).findByText('Add an email address to send the request to')).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/maintenance/3', expect.anything())

    await user.type(within(dialog).getByRole('textbox', { name: 'Their email' }), 'joe@plumber.co.ke')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/maintenance/3', {
        method: 'PATCH',
        json: { status: 'open', priority: 'high', assigned_to: 'Joe Plumber', assigned_email: 'joe@plumber.co.ke', resolution_note: null, notify_assignee: true },
      }),
    )
    expect(await screen.findByText('Request updated and emailed to joe@plumber.co.ke')).toBeInTheDocument()
  })

  it('shows Requests and Expenses tabs, keeps the tab in the URL and opens Expenses from ?tab=expenses', async () => {
    const user = userEvent.setup()
    renderPage(<MaintenancePage />)
    await screen.findByRole('table', { name: 'Maintenance requests' })
    await user.click(screen.getByRole('tab', { name: 'Expenses' }))
    expect(await screen.findByRole('table', { name: 'Expenses' })).toHaveTextContent('New trap')
    expect(screen.queryByRole('table', { name: 'Maintenance requests' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Requests' }))
    expect(await screen.findByRole('table', { name: 'Maintenance requests' })).toBeInTheDocument()
  })

  it('opens on the Expenses tab for ?tab=expenses', async () => {
    renderPage(<MaintenancePage />, '/maintenance?tab=expenses')
    expect(await screen.findByRole('table', { name: 'Expenses' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Expenses', selected: true })).toBeInTheDocument()
  })

  it('has no Expenses tab, and the request screen is unchanged, without expenses.view', async () => {
    current = makeMe('company_staff')
    permissions = ['maintenance.view', 'maintenance.manage']
    const user = userEvent.setup()
    renderPage(<MaintenancePage />, '/maintenance?tab=expenses')
    const table = await screen.findByRole('table', { name: 'Maintenance requests' })
    expect(screen.queryByRole('tab')).not.toBeInTheDocument()
    expect(table).toHaveTextContent('Kitchen sink leaking')
    await user.click(screen.getByRole('button', { name: 'Update Kitchen sink leaking' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kitchen sink leaking' })
    expect(within(dialog).queryByText('Costs')).not.toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith(expect.stringMatching(/^\/expenses/))
  })

  it('lands a user with only expenses.view on the Expenses tab, with no tab strip', async () => {
    current = makeMe('company_staff')
    permissions = ['expenses.view']
    renderPage(<MaintenancePage />)
    expect(await screen.findByRole('table', { name: 'Expenses' })).toBeInTheDocument()
    expect(screen.queryByRole('tab')).not.toBeInTheDocument()
    expect(screen.queryByRole('table', { name: 'Maintenance requests' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New request' })).not.toBeInTheDocument()
  })

  it('shows the request costs with their total in the request dialog and adds one with the request prefilled', async () => {
    const user = userEvent.setup()
    renderPage(<MaintenancePage />)
    await screen.findByRole('table', { name: 'Maintenance requests' })
    await user.click(screen.getByRole('button', { name: 'Update Kitchen sink leaking' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kitchen sink leaking' })
    const costs = await within(dialog).findByRole('table', { name: 'Costs' })
    for (const h of ['Date', 'Description', 'Amount', 'Status']) expect(within(costs).getByRole('columnheader', { name: h })).toBeInTheDocument()
    expect(costs).toHaveTextContent('New trap')
    expect(costs).toHaveTextContent('Plumber visit')
    expect(dialog).toHaveTextContent('Total cost KSh 4,000.00')
    await user.click(within(dialog).getByRole('button', { name: 'Add expense' }))
    const form = await screen.findByRole('dialog', { name: 'Add expense' })
    expect(within(form).getByRole('combobox', { name: 'Property' })).toHaveValue('Elim Springs')
    await pick(user, within(form).getByRole('combobox', { name: /Category/ }), 'Repairs')
    await user.type(within(form).getByRole('textbox', { name: /Description/ }), 'Washer')
    await user.type(within(form).getByRole('textbox', { name: /Amount/ }), '300')
    await user.click(within(form).getByRole('button', { name: 'Add expense' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/expenses', { method: 'POST', json: expect.objectContaining({ maintenance_request_id: 3, property_id: 1, unit_id: 4, amount: '300.00', status: 'unpaid' }) }),
    )
  })

  it('saving a cost from the request dialog does not also save the request', async () => {
    const user = userEvent.setup()
    renderPage(<MaintenancePage />)
    await screen.findByRole('table', { name: 'Maintenance requests' })
    await user.click(screen.getByRole('button', { name: 'Update Kitchen sink leaking' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kitchen sink leaking' })
    await user.click(await within(dialog).findByRole('button', { name: 'Add expense' }))
    const form = await screen.findByRole('dialog', { name: 'Add expense' })
    await pick(user, within(form).getByRole('combobox', { name: /Category/ }), 'Repairs')
    await user.type(within(form).getByRole('textbox', { name: /Description/ }), 'Washer')
    await user.type(within(form).getByRole('textbox', { name: /Amount/ }), '300')
    await user.click(within(form).getByRole('button', { name: 'Add expense' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/expenses', expect.objectContaining({ method: 'POST' })))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Add expense' })).not.toBeInTheDocument())
    expect(mocked.mock.calls.filter(([p]) => p === '/maintenance/3')).toHaveLength(0)
    expect(screen.getByRole('dialog', { name: 'Kitchen sink leaking' })).toBeInTheDocument()
  })

  it('closing a request with its expense form open does not reopen the form on the next request', async () => {
    const other = { ...row, id: 9, title: 'Gate lock broken' }
    const base = mocked.getMockImplementation()!
    mocked.mockImplementation(async (path: string, init?: { method?: string }) =>
      path.startsWith('/maintenance') && !init?.method ? [row, other] : base(path, init),
    )
    const user = userEvent.setup()
    renderPage(<MaintenancePage />)
    await screen.findByRole('table', { name: 'Maintenance requests' })
    await user.click(screen.getByRole('button', { name: 'Update Kitchen sink leaking' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kitchen sink leaking' })
    await user.click(await within(dialog).findByRole('button', { name: 'Add expense' }))
    await screen.findByRole('dialog', { name: 'Add expense' })
    // the request is closed while its expense form is still open (that form goes with it)
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Kitchen sink leaking' })).not.toBeInTheDocument())
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Add expense' })).not.toBeInTheDocument())
    await user.click(screen.getByRole('button', { name: 'Update Gate lock broken' }))
    await screen.findByRole('dialog', { name: 'Gate lock broken' })
    await within(screen.getByRole('dialog', { name: 'Gate lock broken' })).findByRole('button', { name: 'Add expense' })
    expect(screen.queryByRole('dialog', { name: 'Add expense' })).not.toBeInTheDocument()
  })
})
