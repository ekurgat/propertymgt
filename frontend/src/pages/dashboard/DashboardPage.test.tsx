import { screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { Dashboard } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { payment, unmatched } from '../payments/fixtures'
import { DashboardPage } from './DashboardPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const dashboard: Dashboard = {
  collected_this_month: '153000.50',
  billed_this_month: '204000.00',
  arrears_total: '47300.00',
  occupancy: { occupied: 11, total: 12 },
  unmatched_payments: { count: 2, amount: '7500.00' },
  next_billing_date: '2026-12-27',
  recent_payments: [payment(), unmatched],
  collections_by_month: ['2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-11-01', '2026-12-01'].map((month, i) => ({
    month, billed: `${200000 + i * 1000}.00`, collected: `${180000 + i * 1000}.00`,
  })),
}

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/dashboard') return dashboard
    throw new Error(`unexpected ${path}`)
  })
})

const stat = (label: string) => screen.getByText(label).closest('.tenms-stat')!

describe('DashboardPage', () => {
  it('renders the stat cards, the chart table and recent payments from the API', async () => {
    renderPage(<DashboardPage />)
    expect(await screen.findByText('Collected this month')).toBeInTheDocument()
    expect(stat('Collected this month')).toHaveTextContent('KSh 153,000.50')
    expect(stat('Collected this month')).toHaveTextContent('Payments received this month, including deposits and earlier balances')
    expect(stat('Collected this month')).not.toHaveTextContent('%')
    expect(screen.getByText(/Collected counts every payment received in the month/)).toBeInTheDocument()
    expect(stat('Billed this month')).toHaveTextContent('KSh 204,000.00')
    expect(stat('Arrears')).toHaveTextContent('KSh 47,300.00')
    expect(stat('Occupancy')).toHaveTextContent('11 of 12')
    expect(stat('Occupancy')).toHaveTextContent('92% of units let')
    expect(stat('Unmatched payments')).toHaveTextContent('2')
    expect(screen.getByRole('link', { name: /KSh 7,500.00 in Suspense/ })).toHaveAttribute('href', '/payments?tab=suspense')
    expect(stat('Next billing date')).toHaveTextContent('27 Dec 2026')

    const chartTable = screen.getByRole('table', { name: 'Billed and collected by month' })
    expect(chartTable).toHaveTextContent('July 2026')
    expect(chartTable).toHaveTextContent('KSh 185,000.00')

    const recent = screen.getByRole('table', { name: 'Recent payments' })
    expect(recent).toHaveTextContent('SLK4H7XQ2P')
    expect(recent).toHaveTextContent('Suspense · typed B9999')
    expect(screen.getByRole('link', { name: 'INV1042KE' })).toHaveAttribute('href', '/invoices/90')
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
  it('points the billed figure at a draft run waiting to be issued', async () => {
    mocked.mockImplementation(async (path: string) => {
      if (path === '/dashboard') return { ...dashboard, billed_this_month: '0.00' }
      if (path === '/billing-runs')
        return [{ id: 9, period: '2026-12-01', status: 'draft', created_at: '2026-12-05T08:00:00Z', issued_at: null, invoice_count: 11, charges: '330781.00' }]
      throw new Error(`unexpected ${path}`)
    })
    renderPage(<DashboardPage />)
    const link = await screen.findByRole('link', { name: 'December 2026 run is a draft: review and issue' })
    expect(link).toHaveAttribute('href', '/billing/9')
  })
})
