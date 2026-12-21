import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { PlatformDashboard } from '../../api/types'
import { renderPage } from '../../test/render'
import { PlatformDashboardPage } from './PlatformDashboardPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
const mocked = vi.mocked(api)

const DATA: PlatformDashboard = {
  as_at: '2026-12-06',
  companies: { total: 4, pending: 1, active: 2, suspended: 1, new_this_month: 1 },
  totals: { properties: 3, units: 20, occupied: 15, active_tenancies: 15, staff_users: 5, portal_tenants: 9, collected_this_month: '120500.00', payments_this_month: 12, open_maintenance: 2 },
  signups_by_month: Array.from({ length: 12 }, (_, i) => ({ month: `2026-${String(i + 1).padStart(2, '0')}-01`, signups: i === 11 ? 1 : 0 })),
  pending: [{ id: 9, name: 'Waiting Ltd', status: 'pending', email: null, phone: null, created_at: '2026-12-05T10:00:00Z', admin_email: 'boss@waiting.co.ke', hr_enabled: false }],
  by_company: [
    { id: 1, name: 'Kilima Homes', status: 'active', created_at: '2026-08-01T10:00:00Z', admin_email: 'a@kilima.co.ke', properties: 2, units: 14, occupied: 12, staff_users: 3, collected_this_month: '50604.00', last_activity: '2026-12-06T12:00:00Z' },
  ],
}

beforeEach(() => {
  mocked.mockReset()
  mocked.mockResolvedValue(DATA)
})

describe('PlatformDashboardPage', () => {
  it('shows enrolment counts, pending sign-ups and per-company usage', async () => {
    renderPage(<PlatformDashboardPage />)
    expect(await screen.findByText('Companies enrolled')).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/platform/dashboard')
    expect(screen.getByText('2 active · 1 suspended · 1 new this month')).toBeInTheDocument()
    expect(screen.getByText('Awaiting approval')).toBeInTheDocument()
    expect(screen.getAllByText('Waiting Ltd').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Kilima Homes').length).toBeGreaterThan(0)
    expect(screen.getByText('12 / 14')).toBeInTheDocument()
  })
})
