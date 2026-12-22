import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { DepositRow, ExecutiveReport, MaintenanceReportRow, Property, RentRollRow, TenantRegisterRow } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { ReportsPage } from './ReportsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const mockedBlob = vi.mocked(apiBlob)

const register: TenantRegisterRow = {
  tenant_id: 7, tenant_name: 'Mary Wanjiru', phone: '0712 000 111', email: null, id_number: '12345678', tenancy_id: 31, account_number: 'A1001',
  property_id: 1, property_name: 'Elim Springs', unit_id: 4, unit_label: 'B2', start_date: '2026-01-01', end_date: null, monthly_rent: '19000.00',
  deposit_amount: '19000.00', status: 'active', balance: '2500.00',
}
const rentRoll: RentRollRow[] = [
  { property_id: 1, property_name: 'Elim Springs', unit_id: 4, unit_label: 'B2', unit_type: 'one_bedroom', occupied: true, tenant_id: 7, tenant_name: 'Mary Wanjiru',
    account_number: 'A1001', start_date: '2026-01-01', monthly_rent: '19000.00', recurring_charges: '2800.00', expected_monthly: '21800.00', default_rent: '19000.00', balance: '2500.00' },
  { property_id: 1, property_name: 'Elim Springs', unit_id: 5, unit_label: 'B3', unit_type: 'bedsitter', occupied: false, tenant_id: null, tenant_name: null,
    account_number: null, start_date: null, monthly_rent: '0.00', recurring_charges: '0.00', expected_monthly: '0.00', default_rent: '9000.00', balance: '0.00' },
]
const deposit: DepositRow = {
  tenancy_id: 31, tenant_id: 7, tenant_name: 'Mary Wanjiru', account_number: 'A1001', property_name: 'Elim Springs', unit_label: 'B2', status: 'active',
  deposit_required: '19000.00', deposit_paid: '15000.00', deposit_outstanding: '4000.00', deposit_applied: '0.00', deposit_refunded: '0.00', deposit_held: '15000.00',
}
const request: MaintenanceReportRow = {
  id: 3, property_id: 1, property_name: 'Elim Springs', unit_id: 4, unit_label: 'B2', tenancy_id: 31, tenant_name: 'Mary Wanjiru', kind: 'maintenance',
  category: 'plumbing', priority: 'urgent', title: 'Kitchen sink leaking', description: 'Under the sink', status: 'resolved', assigned_to: 'Joe', assigned_email: null, assignee_notified_at: null, unseen_update: false,
  resolution_note: 'Fixed', reported_by_user_id: null, reported_via: 'portal', created_at: '2026-12-01T09:00:00', updated_at: '2026-12-03T09:00:00',
  resolved_at: '2026-12-03T09:00:00', days_open: 2,
}
const executive: ExecutiveReport = {
  as_at: '2026-12-06',
  portfolio: {
    properties: 1, units: 12, occupied: 11, vacant: 1, occupancy_rate: '91.67', expected_monthly: '240000.00', billed_this_month: '230000.00',
    collected_this_month: '180000.00', collection_rate: '78.26', arrears_total: '47300.00', arrears_90_plus: '13000.00', deposits_held: '200000.00',
    open_maintenance: 4, urgent_maintenance: 1,
  },
  properties: [{ property_id: 1, property_name: 'Elim Springs', units: 12, occupied: 11, occupancy_rate: '91.67', expected_monthly: '240000.00',
    billed_this_month: '230000.00', collected_this_month: '180000.00', arrears: '47300.00' }],
  collections_by_month: [{ month: '2026-11-01', billed: '225000.00', collected: '220000.00' }, { month: '2026-12-01', billed: '230000.00', collected: '180000.00' }],
}
const properties = [{ id: 1, name: 'Elim Springs' }, { id: 2, name: 'Kahawa Court' }] as Property[]

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path.startsWith('/reports/tenant-register')) return [register]
    if (path.startsWith('/reports/rent-roll')) return rentRoll
    if (path.startsWith('/reports/deposits')) return [deposit]
    if (path.startsWith('/reports/maintenance')) return [request]
    if (path === '/reports/executive') return executive
    if (path === '/properties') return properties
    throw new Error(`unexpected ${path}`)
  })
  mockedBlob.mockReset()
  mockedBlob.mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'report.pdf' })
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:x'), revokeObjectURL: vi.fn() }))
})
afterEach(() => vi.unstubAllGlobals())

const renderTab = (tab: string) =>
  renderPage(
    <Routes>
      <Route path="/reports" element={<ReportsPage />} />
    </Routes>,
    `/reports?tab=${tab}`,
  )

async function previewCalls(expected: string, title: string) {
  const user = userEvent.setup()
  await user.click(screen.getByRole('button', { name: 'Preview PDF' }))
  expect(await screen.findByTitle(`${title} PDF`)).toHaveAttribute('src', 'blob:x')
  expect(mockedBlob).toHaveBeenCalledWith(expected)
}

describe('Reports: new tabs', () => {
  it('lists every report tab', async () => {
    renderTab('arrears')
    // grouped: overview | money | units and people; Maintenance carries its open-request count (4)
    await waitFor(() => expect(screen.getByRole('tab', { name: /Maintenance/ })).toHaveTextContent('Maintenance4'))
    const tabs = screen.getAllByRole('tab').map((t) => t.textContent)
    expect(tabs).toEqual(['Executive summary', 'Rent roll', 'Collections', 'Arrears', 'Deposits', 'Profit & loss', 'Cashflow', 'Occupancy', 'Tenant register', 'Maintenance4'])
  })

  it('tenant register: rows, status filter in CSV and PDF', async () => {
    const user = userEvent.setup()
    renderTab('register')
    const table = await screen.findByRole('table', { name: 'Tenant register' })
    expect(table).toHaveTextContent('Mary Wanjiru')
    expect(table).toHaveTextContent('B2, Elim Springs')
    expect(table).toHaveTextContent('Active2,500.00')
    expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', '/api/reports/tenant-register?status=active&format=csv')
    await user.click(screen.getByRole('radio', { name: 'All' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/reports/tenant-register?status=all'))
    await previewCalls('/reports/tenant-register?status=all&format=pdf', 'Tenant register')
  })

  it('rent roll: let and vacant units, totals, property filter in the PDF', async () => {
    const user = userEvent.setup()
    renderTab('rent-roll')
    const table = await screen.findByRole('table', { name: 'Rent roll' })
    expect(table).toHaveTextContent('21,800.00')
    expect(within(table).getByText('Vacant')).toBeInTheDocument()
    expect(screen.getByText(/1 of 2 units let/)).toHaveTextContent('Vacant potential KSh 9,000.00')
    await user.click(screen.getByRole('combobox', { name: 'Property' }))
    await user.click(await screen.findByRole('option', { name: 'Kahawa Court', hidden: true }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/reports/rent-roll?property_id=2'))
    expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', '/api/reports/rent-roll?property_id=2&format=csv')
    await previewCalls('/reports/rent-roll?property_id=2&format=pdf', 'Rent roll')
  })

  it('deposits: money columns and PDF', async () => {
    renderTab('deposits')
    const table = await screen.findByRole('table', { name: 'Security deposits' })
    expect(table).toHaveTextContent('15,000.00')
    expect(table).toHaveTextContent('4,000.00')
    expect(mocked).toHaveBeenCalledWith('/reports/deposits?status=all')
    await previewCalls('/reports/deposits?status=all&format=pdf', 'Security deposits')
  })

  it('maintenance: resolution analytics by category and responsible person, complaints first', async () => {
    const user = userEvent.setup()
    renderTab('maintenance')
    await screen.findByRole('table', { name: 'Complaints and maintenance' })
    // the only request is a maintenance one: no complaints to analyse yet
    expect(screen.getByText('No complaints were reported in this period.')).toBeInTheDocument()
    await user.click(screen.getByRole('radio', { name: 'Both' }))
    const byCategory = await screen.findByRole('table', { name: 'Resolution by category' })
    expect(within(byCategory).getByRole('row', { name: /Plumbing/ })).toHaveTextContent(/Plumbing1101002\.0/)
    expect(within(screen.getByRole('table', { name: 'Resolution by responsible person' })).getByRole('row', { name: /Joe/ })).toBeInTheDocument()
    expect(screen.getByText(/1 of 1 request resolved \(100%\), in 2.0 days on average/)).toBeInTheDocument()
  })

  it('maintenance: rows with days open, summary and the date range in the PDF', async () => {
    renderTab('maintenance')
    const table = await screen.findByRole('table', { name: 'Complaints and maintenance' })
    expect(table).toHaveTextContent('Kitchen sink leaking')
    expect(table).toHaveTextContent('2 days')
    expect(screen.getByText(/1 resolved/)).toHaveTextContent('Average 2.0 days to resolve')
    const path = mocked.mock.calls.map(([p]) => p).find((p) => p.startsWith('/reports/maintenance'))!
    expect(path).toMatch(/^\/reports\/maintenance\?from=\d{4}-\d\d-\d\d&to=\d{4}-\d\d-\d\d$/)
    await previewCalls(`${path}&format=pdf`, 'Complaints and maintenance')
  })

  it('executive: KPIs, per-property and monthly tables, PDF without CSV', async () => {
    renderTab('executive')
    expect(await screen.findByRole('table', { name: 'Executive summary by property' })).toHaveTextContent('11 / 12')
    expect(screen.getByRole('table', { name: 'Billed and collected by month' })).toHaveTextContent('November 2026')
    expect(screen.getByText('Of KSh 230,000.00 billed (78.26%)')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Download CSV' })).not.toBeInTheDocument()
    await previewCalls('/reports/executive?format=pdf', 'Executive summary')
  })

  it('existing reports get Preview PDF too', async () => {
    mocked.mockImplementation(async (path: string) => (path.startsWith('/reports/occupancy') ? [] : []))
    renderTab('occupancy')
    await previewCalls('/reports/occupancy?format=pdf', 'Occupancy and vacancy')
  })
})
