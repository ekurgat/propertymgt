import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { makeMe, renderPage } from '../../test/render'
import { StaffPage } from './StaffPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const staff = {
  members: [
    { membership_id: 1, user_id: 1, full_name: 'Ann Admin', email: 'ann@co.ke', role: 'company_admin', is_active: true, role_id: null, role_name: null },
    { membership_id: 2, user_id: 2, full_name: 'Sam Staff', email: 'sam@co.ke', role: 'company_staff', is_active: true, role_id: null, role_name: null },
  ],
  invitations: [],
}
const roles = {
  permissions: [],
  roles: [
    { id: 10, name: 'Staff', is_default: true, permissions: [], members: 1 },
    { id: 11, name: 'Caretaker', is_default: false, permissions: [], members: 0 },
  ],
}

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/staff' && !init?.method) return staff
    if (path === '/roles') return roles
    return undefined
  })
})

async function openAddUser() {
  renderPage(<StaffPage />)
  await screen.findByText('Sam Staff')
  await userEvent.click(screen.getByRole('button', { name: 'Add user' }))
  const dialog = await screen.findByRole('dialog')
  await userEvent.type(within(dialog).getByLabelText(/full name/i), 'Joy Wafula')
  await userEvent.type(within(dialog).getByLabelText(/email/i), 'joy@co.ke')
  return dialog
}

describe('StaffPage', () => {
  it('adds a user at once when a starting password is set', async () => {
    const dialog = await openAddUser()
    await userEvent.type(within(dialog).getByLabelText(/starting password/i), 'starting-pass')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add user' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/staff', {
        method: 'POST',
        json: { role: 'company_staff', role_id: 10, full_name: 'Joy Wafula', email: 'joy@co.ke', password: 'starting-pass' },
      }),
    )
  })

  it('sends an invitation when the password is left blank', async () => {
    const dialog = await openAddUser()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Send invitation' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/staff/invitations', {
        method: 'POST',
        json: { role: 'company_staff', role_id: 10, full_name: 'Joy Wafula', email: 'joy@co.ke' },
      }),
    )
  })

  it('offers a role picker for staff members only', async () => {
    renderPage(<StaffPage />)
    expect(await screen.findByDisplayValue('Staff')).toHaveAccessibleName('Role of Sam Staff')
    expect(screen.queryAllByLabelText('Role of Ann Admin')).toHaveLength(0)
  })
})
