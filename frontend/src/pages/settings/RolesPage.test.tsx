import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { RolesOut } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { RolesPage } from './RolesPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const roles: RolesOut = {
  permissions: [
    { key: 'payments.view', group: 'Payments', label: 'View payments', description: 'See recorded payments.' },
    { key: 'payments.record', group: 'Payments', label: 'Record payments', description: 'Record payments.' },
    { key: 'reports.view', group: 'Reports', label: 'View reports', description: 'Open all reports.' },
  ],
  roles: [
    { id: 1, name: 'Staff', is_default: true, permissions: ['payments.view', 'payments.record', 'reports.view'], members: 2 },
    { id: 2, name: 'Caretaker', is_default: false, permissions: [], members: 0 },
  ],
}

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/roles' && !init?.method) return roles
    if (path === '/roles/permissions') return { ...roles, roles: [roles.roles[0], { ...roles.roles[1], permissions: ['payments.view'] }] }
    return undefined
  })
})

describe('RolesPage', () => {
  it('shows a column per role with the admin column locked', async () => {
    renderPage(<RolesPage />)
    expect(await screen.findByRole('columnheader', { name: /Caretaker/ })).toBeInTheDocument()
    expect(screen.getByRole('columnheader', { name: /^Staff/ })).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: 'Company admin: View payments' })).toBeDisabled()
    expect(screen.getByRole('checkbox', { name: 'Staff: View payments' })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Caretaker: View payments' })).not.toBeChecked()
    expect(screen.getByRole('button', { name: 'Save changes' })).toBeDisabled()
  })

  it('saves only the roles that changed', async () => {
    renderPage(<RolesPage />)
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Caretaker: View payments' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save 1 change' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/roles/permissions', { method: 'PUT', json: { roles: [{ id: 2, permissions: ['payments.view'] }] } }),
    )
    expect(await screen.findByRole('button', { name: 'Save changes' })).toBeDisabled()
  })

  it('ticks a whole group and can discard', async () => {
    renderPage(<RolesPage />)
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Caretaker: all of Payments' }))
    expect(screen.getByRole('checkbox', { name: 'Caretaker: Record payments' })).toBeChecked()
    expect(screen.getByRole('button', { name: 'Save 2 changes' })).toBeEnabled()
    await userEvent.click(screen.getByRole('button', { name: 'Discard' }))
    expect(screen.getByRole('checkbox', { name: 'Caretaker: Record payments' })).not.toBeChecked()
  })

  it('creates a role from a copy', async () => {
    renderPage(<RolesPage />)
    await userEvent.click(await screen.findByRole('button', { name: 'New role' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText(/role name/i), 'Accountant')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Create role' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/roles', { method: 'POST', json: { name: 'Accountant', copy_from_id: null } }))
  })
})
