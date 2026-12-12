import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { ArrearsRow, OccupancyRow } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { ReportsPage } from './ReportsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const arrears: ArrearsRow = {
  tenancy_id: 31, tenant_id: 7, tenant_name: 'Mary Wanjiru', account_number: 'A1001', tenancy_status: 'active', unit_id: 4, unit_label: 'B2',
  property_id: 1, property_name: 'Elim Springs', balance: '38000.00', days_0_30: '0.00', days_31_60: '10000.00', days_61_90: '10000.00',
  days_90_plus: '13000.00', deposit_outstanding: '5000.00',
}
const occupancy: OccupancyRow = { property_id: 1, property_name: 'Elim Springs', total_units: 3, occupied: 2, vacant: 1, occupancy_rate: '66.67' }

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/reports/arrears') return [arrears, { ...arrears, tenancy_id: 32, tenant_id: 8, tenant_name: 'Peter Otieno', tenancy_status: 'ended', balance: '9300.00', days_0_30: '0.00', days_31_60: '0.00', days_61_90: '0.00', days_90_plus: '9300.00', deposit_outstanding: '0.00' }]
    if (path === '/reports/occupancy') return [occupancy]
    if (path.startsWith('/reports/collections')) return []
    if (path === '/properties') return [{ id: 1, name: 'Elim Springs' }, { id: 2, name: 'Kahawa Court' }]
    if (path === '/reports/occupancy?property_id=2') return []
    throw new Error(`unexpected ${path}`)
  })
})

const renderReports = (path = '/reports') =>
  renderPage(
    <Routes>
      <Route path="/reports" element={<ReportsPage />} />
    </Routes>,
    path,
  )

describe('ReportsPage', () => {
  it('shows the arrears buckets with a CSV download link', async () => {
    renderReports()
    const table = await screen.findByRole('table', { name: 'Arrears' })
    expect(table).toHaveTextContent('38,000.00')
    expect(table).toHaveTextContent('13,000.00')
    expect(screen.getByRole('link', { name: 'Mary Wanjiru' })).toHaveAttribute('href', '/tenants/7')
    const stat = (label: string) => screen.getAllByText(label).map((e) => e.closest('.tenms-stat')).find(Boolean)!
    // active = the dashboard figure: buckets of active tenancies, deposit excluded
    expect(stat('Active tenancies')).toHaveTextContent('KSh 33,000.00')
    expect(stat('Moved out')).toHaveTextContent('KSh 9,300.00')
    expect(stat('Deposits unpaid')).toHaveTextContent('KSh 5,000.00')
    expect(screen.getByRole('table', { name: 'Arrears' })).toHaveTextContent(/Peter Otieno\s*Moved out/)
    // ageing: 20,000 of the 42,300 owed is 31–90 days old, 22,300 (53%) over 90 days
    expect(stat('Over 90 days old')).toHaveTextContent('KSh 22,300.00')
    expect(stat('Over 90 days old')).toHaveTextContent('53% of all arrears')
    expect(screen.getByText(/^KSh 42,300.00 owed by 2 tenancies/)).toBeInTheDocument()
    // the tenancy filter narrows the table only
    await userEvent.click(screen.getByRole('radio', { name: 'Moved out' }))
    expect(screen.getByRole('table', { name: 'Arrears' })).not.toHaveTextContent('Mary Wanjiru')
    expect(screen.getByText(/Showing 1 of 2/)).toBeInTheDocument()
    await userEvent.type(screen.getByRole('textbox', { name: 'Filter arrears' }), 'zzz')
    expect(screen.getByText('No matching tenancies')).toBeInTheDocument()
    const csv = screen.getByRole('link', { name: 'Download CSV' })
    expect(csv).toHaveAttribute('href', '/api/reports/arrears?format=csv')
    expect(csv).toHaveAttribute('download')
  })

  it('carries the collections range into the CSV link, and switches tabs', async () => {
    const user = userEvent.setup()
    renderReports('/reports?tab=collections')
    const csv = await screen.findByRole('link', { name: 'Download CSV' })
    const href = csv.getAttribute('href')!
    expect(href).toMatch(/^\/api\/reports\/collections\?from=\d{4}-\d\d-01&to=\d{4}-\d\d-01&format=csv$/)
    expect(mocked).toHaveBeenCalledWith(href.replace('/api', '').replace('&format=csv', ''))

    await user.click(screen.getByRole('tab', { name: 'Occupancy' }))
    expect(await screen.findByRole('table', { name: 'Occupancy' })).toHaveTextContent('66.67%')
    expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', '/api/reports/occupancy?format=csv')
  })

  it('filters every report by the property picked at the top, and keeps it across tabs', async () => {
    const user = userEvent.setup()
    renderReports('/reports?tab=occupancy')
    expect(await screen.findByRole('table', { name: 'Occupancy' })).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Property' })).toHaveValue('All properties')
    await user.click(screen.getByRole('combobox', { name: 'Property' }))
    await user.click(await screen.findByRole('option', { name: 'Kahawa Court', hidden: true }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/reports/occupancy?property_id=2'))
    await waitFor(() => expect(screen.getByRole('combobox', { name: 'Property' })).toHaveValue('Kahawa Court'))
    expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', '/api/reports/occupancy?property_id=2&format=csv')
    await user.click(screen.getByRole('tab', { name: 'Collections' }))
    const href = (await screen.findByRole('link', { name: 'Download CSV' })).getAttribute('href')!
    expect(href).toContain('property_id=2')
  })
})
