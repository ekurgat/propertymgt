import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { MaintenanceRequest, Property, Unit } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { MaintenancePage } from './MaintenancePage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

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

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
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
})