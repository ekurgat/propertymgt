import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { Cashflow, ProfitLoss } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { friendlyError } from '../auth/errors'
import { ReportsPage } from './ReportsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))
vi.mock('../../dates', async (orig) => ({ ...(await orig<typeof import('../../dates')>()), todayISO: () => '2026-12-22' }))

const mocked = vi.mocked(api)
const mockedBlob = vi.mocked(apiBlob)

const pnl: ProfitLoss = {
  date_from: '2026-12-01', date_to: '2026-12-31',
  income: [{ code: 'rent', label: 'Rent', amount: '50000.00' }, { code: 'water', label: 'Water', amount: '4000.00' }],
  income_total: '54000.00',
  expenses: [{ code: 'repairs', label: 'Repairs and maintenance', amount: '12500.00' }],
  staff: [{ code: 'salaries', label: 'Salaries and wages', amount: '20000.00' }],
  costs_total: '32500.00',
  net: '21500.00',
  margin_pct: '39.81',
  warnings: ['One payroll run is still a draft'],
}
const cash: Cashflow = {
  date_from: '2026-12-01', date_to: '2026-12-31',
  money_in: [{ code: 'mpesa', label: 'M-Pesa', amount: '48000.00' }],
  in_total: '48000.00',
  money_out: [{ code: 'repairs', label: 'Repairs and maintenance', amount: '9000.00' }],
  out_total: '9000.00',
  net_movement: '39000.00',
  opening: null, closing: null,
  deposits_held: '75000.00',
  notes: ['Record an opening cash balance in Company settings to see opening and closing cash.'],
}
let pnlPayload: ProfitLoss
let cashPayload: Cashflow

beforeEach(() => {
  pnlPayload = pnl
  cashPayload = cash
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path.startsWith('/reports/profit-loss')) return pnlPayload
    if (path.startsWith('/reports/cashflow')) return cashPayload
    if (path === '/properties') return [{ id: 1, name: 'Elim Springs' }, { id: 2, name: 'Kahawa Court' }]
    if (path.startsWith('/reports/')) return []
    throw new Error(`unexpected ${path}`)
  })
  mockedBlob.mockReset()
  mockedBlob.mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'report.pdf' })
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:x'), revokeObjectURL: vi.fn() }))
})
afterEach(() => vi.unstubAllGlobals())

const renderTab = (tab: string, extra = '') =>
  renderPage(
    <Routes>
      <Route path="/reports" element={<ReportsPage />} />
    </Routes>,
    `/reports?tab=${tab}${extra}`,
  )

describe('Profit & loss tab', () => {
  it('shows the sections, totals, net profit and margin', async () => {
    renderTab('profit-loss')
    const table = await screen.findByRole('table', { name: 'Profit and loss' })
    for (const t of ['Income', 'Rent', 'Water', 'Total income', 'Costs', 'Repairs and maintenance', 'Salaries and wages', 'Total costs', 'Net profit', 'Margin'])
      expect(within(table).getByText(t)).toBeInTheDocument()
    expect(table).toHaveTextContent('Total income54,000.00')
    expect(table).toHaveTextContent('Total costs32,500.00')
    expect(table).toHaveTextContent('Net profit21,500.00')
    expect(table).toHaveTextContent('Margin39.81%')
    expect(screen.getByText('One payroll run is still a draft')).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/reports/profit-loss?date_from=2026-12-01&date_to=2026-12-31')
  })

  it('shows a loss as "Net loss" with the amount in brackets, and a dash for a missing margin', async () => {
    pnlPayload = { ...pnl, income: [], income_total: '0.00', net: '-1200.00', margin_pct: null }
    renderTab('profit-loss')
    const table = await screen.findByRole('table', { name: 'Profit and loss' })
    expect(within(table).getByText('Net loss')).toBeInTheDocument()
    expect(within(table).queryByText('Net profit')).not.toBeInTheDocument()
    expect(table).toHaveTextContent('Net loss(1,200.00)')
    expect(table).not.toHaveTextContent('-1,200.00')
    expect(table).toHaveTextContent('Margin–')
  })

  it('shows a negative line inside a section and a negative total in brackets', async () => {
    pnlPayload = { ...pnl, income: [{ code: 'other', label: 'Other income', amount: '-106670.50' }], income_total: '-106670.50', net: '-139170.50', margin_pct: null }
    renderTab('profit-loss')
    const table = await screen.findByRole('table', { name: 'Profit and loss' })
    expect(table).toHaveTextContent('Other income(106,670.50)')
    expect(table).toHaveTextContent('Total income(106,670.50)')
    expect(table).toHaveTextContent('Net loss(139,170.50)')
    expect(table).not.toHaveTextContent('-')
  })

  it("shows the API's reason when the period is refused", async () => {
    mocked.mockImplementation(async (path: string) => {
      if (path.startsWith('/reports/profit-loss')) throw Object.assign(new Error('invalid_report_period'), { code: 'invalid_report_period' })
      if (path === '/properties') return []
      return []
    })
    renderTab('profit-loss')
    expect(await screen.findByText(friendlyError({ code: 'invalid_report_period' }))).toBeInTheDocument()
    expect(friendlyError({ code: 'invalid_report_period' })).toMatch(/366 days/)
    expect(screen.queryByText('Could not load the report.')).not.toBeInTheDocument()
  })

  it('refetches with the new period when a preset is picked', async () => {
    const user = userEvent.setup()
    renderTab('profit-loss')
    await screen.findByRole('table', { name: 'Profit and loss' })
    await user.click(screen.getByRole('button', { name: 'Last month' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/reports/profit-loss?date_from=2026-11-01&date_to=2026-11-30'))
    await user.click(screen.getByRole('button', { name: 'This quarter' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/reports/profit-loss?date_from=2026-10-01&date_to=2026-12-31'))
    await user.click(screen.getByRole('button', { name: 'This year' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/reports/profit-loss?date_from=2026-01-01&date_to=2026-12-31'))
  })

  it('carries the same period and property into the CSV and PDF', async () => {
    const user = userEvent.setup()
    renderTab('profit-loss', '&property=2')
    await screen.findByRole('table', { name: 'Profit and loss' })
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/reports/profit-loss?date_from=2026-12-01&date_to=2026-12-31&property_id=2'))
    await user.click(screen.getByRole('button', { name: 'Last month' }))
    const qs = 'date_from=2026-11-01&date_to=2026-11-30&property_id=2'
    await waitFor(() => expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', `/api/reports/profit-loss?${qs}&format=csv`))
    await user.click(screen.getByRole('button', { name: 'Preview PDF' }))
    await waitFor(() => expect(mockedBlob).toHaveBeenCalledWith(`/reports/profit-loss?${qs}&format=pdf`))
  })
})

describe('Cashflow tab', () => {
  it('shows money in and out, the net movement, the deposits memo and the note when there is no opening balance', async () => {
    renderTab('cashflow')
    const table = await screen.findByRole('table', { name: 'Cashflow' })
    for (const t of ['Money in', 'M-Pesa', 'Total money in', 'Money out', 'Total money out', 'Net cash movement'])
      expect(within(table).getByText(t)).toBeInTheDocument()
    expect(table).toHaveTextContent('Net cash movement39,000.00')
    expect(table).toHaveTextContent('Tenant deposits held today75,000.00')
    expect(within(table).queryByText('Opening cash')).not.toBeInTheDocument()
    expect(within(table).queryByText('Closing cash')).not.toBeInTheDocument()
    expect(screen.getByText(/Record an opening cash balance in Company settings/)).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/reports/cashflow?date_from=2026-12-01&date_to=2026-12-31')
  })

  it('shows opening and closing cash when the payload has them', async () => {
    cashPayload = { ...cash, opening: '100000.00', closing: '139000.00', notes: [] }
    renderTab('cashflow')
    const table = await screen.findByRole('table', { name: 'Cashflow' })
    expect(table).toHaveTextContent('Opening cash100,000.00')
    expect(table).toHaveTextContent('Closing cash139,000.00')
    expect(screen.queryByText(/Record an opening cash balance/)).not.toBeInTheDocument()
  })

  it('shows a negative net movement and negative opening and closing cash in brackets', async () => {
    cashPayload = { ...cash, money_in: [], in_total: '0.00', net_movement: '-9000.00', opening: '-1000.00', closing: '-10000.00', notes: [] }
    renderTab('cashflow')
    const table = await screen.findByRole('table', { name: 'Cashflow' })
    expect(table).toHaveTextContent('Net cash movement(9,000.00)')
    expect(table).toHaveTextContent('Opening cash(1,000.00)')
    expect(table).toHaveTextContent('Closing cash(10,000.00)')
    expect(table).not.toHaveTextContent('-')
  })

  it('carries the period and property into the PDF', async () => {
    const user = userEvent.setup()
    renderTab('cashflow', '&property=1')
    await screen.findByRole('table', { name: 'Cashflow' })
    await user.click(screen.getByRole('button', { name: 'Preview PDF' }))
    await waitFor(() => expect(mockedBlob).toHaveBeenCalledWith('/reports/cashflow?date_from=2026-12-01&date_to=2026-12-31&property_id=1&format=pdf'))
  })
})
