import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { TenantListItem } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { TenantsPage } from './TenantsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const base = { email: null, unit_id: 10, property_id: 1, property_name: 'Elim Springs' }
const rows: TenantListItem[] = [
  { ...base, id: 1, full_name: 'Steve Otieno', phone: '0712000000', tenancy_id: 5, tenancy_status: 'active', account_number: 'A1001', unit_label: 'A1', balance: '10300.00' },
  { ...base, id: 2, full_name: 'Mary Wanjiru', phone: null, tenancy_id: 6, tenancy_status: 'ended', account_number: 'A1002', unit_label: 'B2', balance: '-500.00' },
]

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async () => rows)
})

describe('TenantsPage', () => {
  it('lists tenants with account, unit, status and a toned balance', async () => {
    renderPage(<TenantsPage />)
    const link = await screen.findByRole('link', { name: 'Steve Otieno' })
    expect(link).toHaveAttribute('href', '/tenants/1')
    const steve = link.closest('tr')!
    expect(within(steve).getByText('A1001')).toBeInTheDocument()
    expect(within(steve).getByText('Active')).toBeInTheDocument()
    expect(within(steve).getByText('KSh 10,300.00')).toHaveAttribute('data-tone', 'debit')
    const mary = screen.getByRole('link', { name: 'Mary Wanjiru' }).closest('tr')!
    expect(within(mary).getByText('Ended')).toBeInTheDocument()
    expect(within(mary).getByText('KSh 500.00 CR')).toHaveAttribute('data-tone', 'credit')
    expect(mocked).toHaveBeenCalledWith('/tenants?status=active')
  })

  it('searches and filters by status', async () => {
    renderPage(<TenantsPage />)
    await screen.findByText('Steve Otieno')
    await userEvent.click(screen.getByRole('radio', { name: 'All' }))
    await userEvent.type(screen.getByRole('textbox', { name: /search tenants/i }), 'A1')
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/tenants?status=all&q=A1'))
  })
})
