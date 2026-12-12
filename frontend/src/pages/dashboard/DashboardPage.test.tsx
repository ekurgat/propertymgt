import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import dayjs from 'dayjs'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { BillingRunSummary, Dashboard, Property } from '../../api/types'
import { todayISO } from '../../dates'
import { makeMe, renderPage } from '../../test/render'
import { payment, unmatched } from '../payments/fixtures'
import { DashboardPage } from './DashboardPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const months = (n: number) => Array.from({ length: n }, (_, i) => dayjs('2026-12-01').subtract(n - 1 - i, 'month').format('YYYY-MM-01'))
const suggested = {
  ...unmatched,
  id: 52,
  reference: 'A5QPMD8KV',
  account_ref: 'A1O04',
  suggested_match: { tenant_id: 9, tenant_name: 'Grace Wanjiku', account_number: 'A1004', unit_label: 'A4', invoice_id: 77, invoice_number: 'INV1051KE', reason: 'typo O→0' },
}
const dashboard: Dashboard = {
  collected_this_month: '153000.50',
  billed_this_month: '204000.00',
  arrears_total: '47300.00',
  occupancy: { occupied: 11, total: 12 },
  unmatched_payments: { count: 2, amount: '7500.00' },
  next_billing_date: dayjs(todayISO()).add(21, 'day').format('YYYY-MM-DD'),
  recent_payments: [payment(), unmatched, suggested],
  collections_by_month: months(6).map((month, i) => ({ month, billed: `${200000 + i * 1000}.00`, collected: `${180000 + i * 1000}.00` })),
  collected_trend: { this_month_to_date: '153000.50', last_month_same_period: '136607.59', change_pct: 12 },
}
const twelve: Dashboard = {
  ...dashboard,
  collections_by_month: months(12).map((month) => ({ month, billed: '100000.00', collected: '50000.00' })),
}
const draftRun: BillingRunSummary = { id: 9, period: '2026-12-01', status: 'draft', created_at: '2026-12-05T08:00:00Z', issued_at: null, invoice_count: 11, charges: '330781.00' }

const prop = (id: number, name: string): Property => ({ id, name, location: null, water_rate_override: null, is_active: true, unit_count: 6, occupied_count: 5 })
const kilimaCourt: Dashboard = {
  ...dashboard,
  collected_this_month: '40000.00',
  billed_this_month: '55000.00',
  arrears_total: '12000.00',
  occupancy: { occupied: 5, total: 6 },
  recent_payments: [payment()],
  collected_trend: { this_month_to_date: '40000.00', last_month_same_period: '0.00', change_pct: null },
}

function serve(d: Dashboard = dashboard, runs: BillingRunSummary[] = [], properties: Property[] = []) {
  mocked.mockImplementation(async (path: string) => {
    if (path === '/properties') return properties
    if (path === '/dashboard?months=6&property_id=2') return kilimaCourt
    if (path === '/dashboard?months=6') return d
    if (path === '/dashboard?months=12') return twelve
    if (path === '/billing-runs') return runs
    throw new Error(`unexpected ${path}`)
  })
}

beforeEach(() => {
  mocked.mockReset()
  serve()
})

const stat = (label: string) => screen.getByText(label).closest('.tenms-stat') as HTMLElement

describe('DashboardPage', () => {
  it('renders the stat cards, the chart table and recent payments from the API', async () => {
    renderPage(<DashboardPage />)
    expect(await screen.findByText('Collected this month')).toBeInTheDocument()
    expect(stat('Collected this month')).toHaveTextContent('KSh 153,000.50')
    expect(stat('Collected this month')).toHaveTextContent('Payments received this month, including deposits and earlier balances')
    expect(stat('Collected this month')).toHaveTextContent('+12% vs last month')
    expect(screen.getAllByText(/Collected counts every payment received in the month/).length).toBeGreaterThan(0)
    expect(stat('Billed this month')).toHaveTextContent('KSh 204,000.00')
    expect(within(stat('Billed this month')).getByRole('link', { name: 'View billing' })).toHaveAttribute('href', '/billing')
    expect(stat('Arrears')).toHaveTextContent('KSh 47,300.00')
    expect(stat('Arrears')).toHaveTextContent('Active tenants')
    expect(within(stat('Arrears')).getByRole('link', { name: 'View aging breakdown' })).toHaveAttribute('href', '/reports?tab=arrears')
    expect(stat('Occupancy')).toHaveTextContent('11 of 12')
    expect(stat('Occupancy')).toHaveTextContent('92% let')
    expect(stat('Occupancy')).toHaveTextContent('1 unit vacant')
    expect(within(stat('Occupancy')).getByRole('progressbar', { name: '92% of units let' })).toBeInTheDocument()
    expect(within(stat('Occupancy')).getByRole('link', { name: 'Manage units' })).toHaveAttribute('href', '/properties')
    expect(stat('Unmatched payments')).toHaveTextContent('2')
    expect(stat('Unmatched payments')).toHaveTextContent('Action needed')
    expect(stat('Unmatched payments')).toHaveTextContent('KSh 7,500.00 in Suspense to assign')
    expect(within(stat('Unmatched payments')).getByRole('link', { name: 'Assign now' })).toHaveAttribute('href', '/payments?tab=suspense')
    expect(stat('Next billing date')).toHaveTextContent(dayjs(dashboard.next_billing_date).format('D MMM YYYY'))
    expect(stat('Next billing date')).toHaveTextContent('In 21 days')
    expect(within(stat('Next billing date')).getByRole('link', { name: 'Open Billing' })).toHaveAttribute('href', '/billing')
    expect(screen.getByRole('link', { name: 'Record payment' })).toHaveAttribute('href', '/payments?record=1')

    const chartTable = screen.getByRole('table', { name: 'Billed and collected by month' })
    expect(chartTable).toHaveTextContent('July 2026')
    expect(chartTable).toHaveTextContent('KSh 185,000.00')

    const recent = screen.getByRole('table', { name: 'Recent payments' })
    expect(recent).toHaveTextContent('SLK4H7XQ2P')
    expect(recent).toHaveTextContent('Suspense · typed B9999')
    expect(screen.getByRole('link', { name: 'INV1042KE' })).toHaveAttribute('href', '/invoices/90')
  })

  it('totals the chart window with integer maths and switches to 12 months', async () => {
    renderPage(<DashboardPage />)
    expect(await screen.findByText('Billed against collected, last 6 months.')).toBeInTheDocument()
    // 200,000 … 205,000 billed = 1,215,000; 180,000 … 185,000 collected = 1,095,000; 90%
    const card = screen.getByText('Billed against collected, last 6 months.').closest('section') as HTMLElement
    expect(card).toHaveTextContent('KSh 1,215,000.00')
    expect(card).toHaveTextContent('KSh 1,095,000.00')
    expect(card).toHaveTextContent('Collection ratio90%')
    fireEvent.click(screen.getByRole('radio', { name: '12 months' }))
    expect(await screen.findByText('Billed against collected, last 12 months.')).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/dashboard?months=12')
    await waitFor(() => expect(screen.getByRole('table', { name: 'Billed and collected by month' })).toHaveTextContent('January 2026'))
    expect(screen.getByText('Billed against collected, last 12 months.').closest('section')).toHaveTextContent('Collection ratio50%')
  })

  it('shows a fall in amber with a minus sign, and no chip without a comparison', async () => {
    serve({ ...dashboard, collected_trend: { this_month_to_date: '1.00', last_month_same_period: '2.00', change_pct: -8 } })
    const { unmount } = renderPage(<DashboardPage />)
    expect(await screen.findByText('−8% vs last month')).toBeInTheDocument()
    unmount()
    serve({ ...dashboard, collected_trend: { this_month_to_date: '1.00', last_month_same_period: '0.00', change_pct: null } })
    renderPage(<DashboardPage />)
    await screen.findByText('Collected this month')
    expect(stat('Collected this month')).not.toHaveTextContent('%')
  })

  it('says all matched when Suspense is clear', async () => {
    serve({ ...dashboard, unmatched_payments: { count: 0, amount: '0.00' } })
    renderPage(<DashboardPage />)
    await screen.findByText('Unmatched payments')
    expect(stat('Unmatched payments')).toHaveTextContent('All matched')
    expect(within(stat('Unmatched payments')).queryByRole('link')).not.toBeInTheDocument()
  })

  it('filters recent payments by status and search, and points unmatched rows at Suspense with the suggestion', async () => {
    renderPage(<DashboardPage />)
    const recent = await screen.findByRole('table', { name: 'Recent payments' })
    expect(within(recent).getByText(/Suggested: A1004 · Grace Wanjiku \(typo O→0\)/)).toBeInTheDocument()
    expect(within(recent).getByRole('link', { name: 'Assign A5QPMD8KV' })).toHaveAttribute('href', '/payments?tab=suspense')
    const unmatchedRow = within(recent).getByText('A5QPMD8KV').closest('tr')!
    expect(unmatchedRow).toHaveAttribute('data-tint', 'orange')

    fireEvent.click(screen.getByRole('radio', { name: /^Unmatched/ }))
    expect(within(screen.getByRole('table', { name: 'Recent payments' })).queryByText('SLK4H7XQ2P')).not.toBeInTheDocument()
    expect(within(screen.getByRole('table', { name: 'Recent payments' })).getByText('A5QPMD8KV')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('radio', { name: /^All/ }))
    fireEvent.change(screen.getByRole('textbox', { name: 'Filter recent payments' }), { target: { value: 'inv1042' } })
    const filtered = screen.getByRole('table', { name: 'Recent payments' })
    expect(within(filtered).getByText('SLK4H7XQ2P')).toBeInTheDocument()
    expect(within(filtered).queryByText('A5QPMD8KV')).not.toBeInTheDocument()

    fireEvent.change(screen.getByRole('textbox', { name: 'Filter recent payments' }), { target: { value: 'nothing-like-this' } })
    expect(screen.getByText('No payments match')).toBeInTheDocument()
  })

  it('keeps the aria-hidden chart out of the tab order', async () => {
    // Recharts measures clientWidth/clientHeight (0 in jsdom): give elements a size so the svg renders.
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(600)
    vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(260)
    renderPage(<DashboardPage />)
    const chart = await screen.findByTestId('collections-chart')
    expect(chart).toHaveAttribute('aria-hidden', 'true')
    await waitFor(() => expect(chart.querySelector('svg.recharts-surface')).not.toBeNull())
    const focusable = chart.querySelectorAll('a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])')
    expect(focusable).toHaveLength(0)
    vi.restoreAllMocks()
  })

  it('points the billed figure and the header at a draft run waiting to be issued', async () => {
    serve({ ...dashboard, billed_this_month: '0.00' }, [draftRun])
    renderPage(<DashboardPage />)
    const link = await screen.findByRole('link', { name: 'Review & issue' })
    expect(link).toHaveAttribute('href', '/billing/9')
    expect(stat('Billed this month')).toHaveTextContent('Draft run')
    expect(stat('Billed this month')).toHaveTextContent('December 2026 run is a draft: review and issue')
    expect(screen.getByRole('link', { name: 'Review Dec 2026 draft' })).toHaveAttribute('href', '/billing/9')
  })

  it('marks the month issued once its run is out', async () => {
    serve(dashboard, [{ ...draftRun, status: 'issued', issued_at: '2026-12-05T09:00:00Z' }])
    renderPage(<DashboardPage />)
    await screen.findByText('Billed this month')
    await waitFor(() => expect(stat('Billed this month')).toHaveTextContent('Issued'))
  })

  it('has no property picker for a company with a single property', async () => {
    serve(dashboard, [], [prop(1, 'Mvule Gardens')])
    renderPage(<DashboardPage />)
    expect(await screen.findByText('Collected this month')).toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: 'Dashboard view' })).not.toBeInTheDocument()
  })

  it('shows one property when the view is ?property=<id>', async () => {
    serve(dashboard, [], [prop(1, 'Mvule Gardens'), prop(2, 'Kilima Court')])
    renderPage(<DashboardPage />, '/dashboard?property=2')
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/dashboard?months=6&property_id=2'))
    await waitFor(() => expect(stat('Collected this month')).toHaveTextContent('KSh 40,000.00'))
    expect(screen.getByRole('combobox', { name: 'Dashboard view' })).toHaveValue('Kilima Court')
    expect(stat('Arrears')).toHaveTextContent('KSh 12,000.00')
    expect(stat('Arrears')).toHaveTextContent('Owed by active tenants of Kilima Court')
    expect(stat('Occupancy')).toHaveTextContent('5 of 6')
    expect(within(stat('Occupancy')).getByRole('link', { name: 'Manage units' })).toHaveAttribute('href', '/properties/2')
    // suspense belongs to no property: the card says so and keeps the company figure
    expect(stat('Unmatched payments, all properties')).toHaveTextContent('KSh 7,500.00 in Suspense to assign')
    expect(screen.getByText('Payments from tenants of Kilima Court.')).toBeInTheDocument()
  })

  it('stays on the company view and offers the picker when no property is chosen', async () => {
    serve(dashboard, [], [prop(1, 'Mvule Gardens'), prop(2, 'Kilima Court')])
    renderPage(<DashboardPage />)
    expect(await screen.findByRole('combobox', { name: 'Dashboard view' })).toHaveValue('All properties')
    expect(stat('Collected this month')).toHaveTextContent('KSh 153,000.50')
    expect(mocked).not.toHaveBeenCalledWith('/dashboard?months=6&property_id=2')
  })
})
