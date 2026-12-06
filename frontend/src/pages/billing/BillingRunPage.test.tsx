import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { BillingRunDetail, BillingRunInvoice, InvoiceLine } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { BillingRunPage } from './BillingRunPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const line = (id: number, category: InvoiceLine['category'], description: string, amount: string, flags: InvoiceLine['flags'] = []): InvoiceLine => ({
  id, category, description, quantity: null, rate: null, amount, meta: null, flags,
})
const invoice = (id: number, unit: string, tenant: string, lines: InvoiceLine[], charges: string, flags: BillingRunInvoice['flags'] = []): BillingRunInvoice => ({
  id, number: null, status: 'draft', tenancy_id: id, tenant_name: tenant, unit_label: unit, property_id: 1, property_name: 'Elim Springs',
  charges, balance_bf: '-500.00', bf_provisional: true, total: charges, lines, flags,
})
const run: BillingRunDetail = {
  id: 3, period: '2027-01-01', status: 'draft', created_at: '2026-12-05T08:00:00Z', issued_at: null, invoice_count: 2, charges: '40500.50',
  properties: [{ property_id: 1, property_name: 'Elim Springs', invoice_count: 2, charges: '40500.50' }],
  invoices: [
    invoice(20, 'A1', 'Steve Otieno', [line(1, 'rent', 'Rent January 2027', '19000.00'), line(2, 'water', 'Water (no new meter reading)', '0.00', ['no_reading'])], '19000.00', ['no_reading']),
    invoice(21, 'A2', 'Mary Wanjiru', [line(3, 'rent', 'Rent January 2027', '21500.50')], '21500.50'),
  ],
  flag_count: 1,
  missing_count: 0,
  is_latest: true,
}

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/billing-runs/3') return run
    if (path === '/billing-runs') return [run]
    if (path === '/billing-runs/3/issue') return { ...run, status: 'issued' }
    if (path === '/invoices/20/lines') return line(9, 'damages', 'Broken window', '1500.00')
    throw new Error(`unexpected ${path}`)
  })
})

const renderRun = () =>
  renderPage(
    <Routes>
      <Route path="/billing/:id" element={<BillingRunPage />} />
    </Routes>,
    '/billing/3',
  )

describe('BillingRunPage', () => {
  it('asks for a refresh when tenancies are missing from the run', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string) => {
      if (path === '/billing-runs/3') return { ...run, missing_count: 2 }
      if (path === '/billing-runs') return [run]
      if (path === '/billing-runs/3/refresh') return run
      throw new Error(`unexpected ${path}`)
    })
    renderRun()
    expect(await screen.findByText('2 tenancies are not in this run yet')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Refresh run' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/billing-runs/3/refresh', { method: 'POST' }))
    await waitFor(() => expect(screen.queryByText('2 tenancies are not in this run yet')).not.toBeInTheDocument())
  })

  it('offers no refresh for a draft run that is not the latest', async () => {
    mocked.mockImplementation(async (path: string) => {
      if (path === '/billing-runs/3') return { ...run, missing_count: 1, is_latest: false }
      throw new Error(`unexpected ${path}`)
    })
    renderRun()
    expect(await screen.findByText(/Newer runs exist, so this run can't be refreshed/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^refresh/i })).not.toBeInTheDocument()
  })

  it('blocks issuing a stale draft run and links to the latest run', async () => {
    mocked.mockImplementation(async (path: string) => {
      if (path === '/billing-runs/3') return { ...run, missing_count: 1, is_latest: false }
      throw new Error(`unexpected ${path}`)
    })
    renderRun()
    expect(await screen.findByText(/Refresh the latest run, then this run can be issued\./)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /issue invoices/i })).toBeDisabled()
    expect(screen.getByRole('link', { name: 'Go to the latest run' })).toHaveAttribute('href', '/billing')
  })

  it('does not block issuing a latest run or a complete older run', async () => {
    mocked.mockImplementation(async (path: string) => {
      if (path === '/billing-runs/3') return { ...run, missing_count: 0, is_latest: false }
      throw new Error(`unexpected ${path}`)
    })
    renderRun()
    expect(await screen.findByRole('button', { name: /issue invoices/i })).toBeEnabled()
  })

  it('shows totals and flags, and issues after confirmation', async () => {
    const user = userEvent.setup()
    renderRun()
    expect(await screen.findByRole('heading', { name: 'January 2027 billing run' })).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Totals by property' })).toHaveTextContent('Elim Springs')
    expect(screen.getAllByText('No new reading').length).toBeGreaterThan(0)

    await user.click(screen.getByRole('button', { name: 'Issue invoices' }))
    expect(await screen.findByText(/2 draft invoices totalling KSh 40,500.50 in new charges/)).toBeInTheDocument()
    expect(screen.getByText(/1 invoice still has flags to check/)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/billing-runs/3/issue', expect.anything())
    await user.click(screen.getByRole('button', { name: 'Issue 2 invoices' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/billing-runs/3/issue', { method: 'POST' }))
    expect(await screen.findByText(/invoices issued/i)).toBeInTheDocument()
  })

  it('adds a draft line with the right payload and rejects a negative rent', async () => {
    const user = userEvent.setup()
    renderRun()
    await user.click(await screen.findByRole('button', { name: /A1\s*Steve Otieno/ }))
    expect(await screen.findByText('Water (no new meter reading)')).toBeVisible()
    await user.click(screen.getAllByRole('button', { name: 'Add line' })[0])

    const dialog = await screen.findByRole('dialog', { name: 'Add line' })
    await user.click(screen.getByRole('combobox', { name: 'Category' }))
    await user.click(await screen.findByRole('option', { name: 'Rent', hidden: true }))
    await user.type(screen.getByRole('textbox', { name: /description/i }), 'Rent adjustment')
    await user.type(screen.getByRole('textbox', { name: 'Amount' }), '-500')
    await user.click(within(dialog).getByRole('button', { name: 'Add line' }))
    expect(await screen.findByText(/Rent cannot be negative/)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/invoices/20/lines', expect.anything())

    await user.click(screen.getByRole('combobox', { name: 'Category' }))
    await user.click(await screen.findByRole('option', { name: 'Damages', hidden: true }))
    await user.clear(screen.getByRole('textbox', { name: /description/i }))
    await user.type(screen.getByRole('textbox', { name: /description/i }), 'Broken window')
    await user.clear(screen.getByRole('textbox', { name: 'Amount' }))
    await user.type(screen.getByRole('textbox', { name: 'Quantity' }), '1')
    await user.type(screen.getByRole('textbox', { name: 'Rate' }), '1500')
    expect(dialog).toHaveTextContent('quantity × rate = KSh 1,500.00')
    await user.click(within(dialog).getByRole('button', { name: 'Add line' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/invoices/20/lines', {
        method: 'POST',
        json: { category: 'damages', description: 'Broken window', quantity: '1.00', rate: '1500.00' },
      }),
    )
  })

  it('offers Refresh only on the latest run', async () => {
    renderRun()
    expect(await screen.findByRole('button', { name: 'Refresh' })).toBeInTheDocument()
  })

  it('hides Refresh on an older run', async () => {
    mocked.mockImplementation(async (path: string) => {
      if (path === '/billing-runs/3') return { ...run, is_latest: false }
      throw new Error(`unexpected ${path}`)
    })
    renderRun()
    expect(await screen.findByRole('heading', { name: 'January 2027 billing run' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Issue invoices' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Refresh' })).not.toBeInTheDocument()
  })
})
