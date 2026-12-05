import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { MembershipRole } from '../../api/types'
import { api } from '../../api/client'
import { makeMe, renderPage } from '../../test/render'
import { CompanySettingsPage } from './CompanySettingsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
let role: MembershipRole = 'company_staff'
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe(role) }) }))

const mocked = vi.mocked(api)
const company = {
  id: 5, status: 'active', name: 'Co', email: null, phone: null, po_box: null, address: null,
  paybill: null, token_paybill: null, water_rate: '150.00', billing_day: 1, due_day: 5, move_in_charge_mode: 'prorated',
}

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => (path === '/company' ? company : undefined))
  globalThis.fetch = vi.fn().mockResolvedValue(new Response(null, { status: 404 }))
  URL.createObjectURL = vi.fn()
})

describe('CompanySettingsPage', () => {
  it('staff sees read-only form', async () => {
    role = 'company_staff'
    renderPage(<CompanySettingsPage />)
    const name = await screen.findByLabelText(/company name/i)
    expect(name).toBeDisabled()
    expect(screen.getByLabelText(/billing day/i)).toBeDisabled()
    expect(screen.queryByRole('button', { name: /save/i })).not.toBeInTheDocument()
  })

  it('billing day above 28 shows error and does not submit', async () => {
    role = 'company_admin'
    renderPage(<CompanySettingsPage />)
    const day = await screen.findByLabelText(/billing day/i)
    await userEvent.clear(day)
    await userEvent.type(day, '30')
    await userEvent.click(screen.getByRole('button', { name: /save/i }))
    expect(await screen.findByText(/between 1 and 28/i)).toBeInTheDocument()
    await waitFor(() => expect(mocked).not.toHaveBeenCalledWith('/company', expect.objectContaining({ method: 'PUT' })))
  })
})
