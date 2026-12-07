import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient } from '@tanstack/react-query'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob, ApiError } from '../../api/client'
import type { InvoiceDetail } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { InvoiceDetailPage } from './InvoiceDetailPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const invoice: InvoiceDetail = {
  id: 30, number: 'INV1005KE', kind: 'monthly', status: 'open', period: '2026-12-01', billed_on: '2026-11-25', due_on: '2026-12-05',
  billing_run_id: 3, tenancy_id: 7, account_number: 'A1001', tenant_id: 42, tenant_name: 'Steve Otieno', unit_id: 10, unit_label: 'A1',
  property_id: 1, property_name: 'Elim Springs', charges: '21160.00', balance_bf: '-500.00', bf_provisional: false, total: '20660.00',
  paid: '10000.00', balance_due: '10660.00', void_reason: null, issued_at: '2026-11-25T07:00:00Z',
  tenant: { id: 42, title: 'Mr', full_name: 'Steve Otieno', email: null, phone: null },
  lines: [
    { id: 1, category: 'rent', description: 'Rent December 2026', quantity: null, rate: null, amount: '19000.00', meta: null, flags: [] },
    { id: 2, category: 'water', description: 'Water (Prev: 127, Curr: 139) 12 m³ @ 180.00 KSh/m³', quantity: '12.00', rate: '180.00', amount: '2160.00', meta: null, flags: [] },
  ],
  payments: [{ id: 50, amount: '10000.00', paid_at: '2026-12-02T09:30:00Z', method: 'mpesa', reference: 'QKX12ABC', status: 'matched' }],
  flags: [],
}

let voidResult: () => unknown
beforeEach(() => {
  mocked.mockReset()
  voidResult = () => ({ ...invoice, status: 'void', void_reason: 'Billed the wrong unit' })
  mocked.mockImplementation(async (path: string) => {
    if (path === '/invoices/30') return invoice
    if (path === '/invoices/30/void') return voidResult()
    if (path === '/invoice-lines/2') return invoice.lines[1]
    throw new Error(`unexpected ${path}`)
  })
})

const renderInvoice = () =>
  renderPage(
    <Routes>
      <Route path="/invoices/:id" element={<InvoiceDetailPage />} />
    </Routes>,
    '/invoices/30',
  )

/** The StatCard holding `label`: its label, figure and hint. */
const stat = (label: string) => screen.getByText(label, { selector: 'p' }).closest('.tenms-stat') as HTMLElement

describe('InvoiceDetailPage', () => {
  it('shows the B/F, total, paid and balance due summary, lines, payments and the PDF link', async () => {
    const user = userEvent.setup()
    renderInvoice()
    expect(await screen.findByRole('heading', { name: 'Invoice INV1005KE' })).toBeInTheDocument()
    expect(within(stat('Balance B/F')).getByText('KSh 500.00 CR')).toHaveAttribute('data-tone', 'credit')
    expect(within(stat('Total')).getByText('KSh 20,660.00')).toBeInTheDocument()
    expect(within(stat('Paid')).getByText('KSh 10,000.00')).toBeInTheDocument()
    expect(within(stat('Balance due')).getByText('KSh 10,660.00')).toBeInTheDocument()
    expect(screen.getByRole('table', { name: 'Invoice lines' })).toHaveTextContent('KSh 2,160.00')
    expect(screen.getByRole('table', { name: 'Payments' })).toHaveTextContent('QKX12ABC')
    // the PDF opens in the preview modal first; downloading happens from there
    vi.mocked(apiBlob).mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'INV1005KE.pdf' })
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:invoice'), revokeObjectURL: vi.fn() }))
    await user.click(screen.getByRole('button', { name: 'View PDF' }))
    expect(await screen.findByTitle('Invoice INV1005KE PDF')).toHaveAttribute('src', 'blob:invoice')
    expect(apiBlob).toHaveBeenCalledWith('/invoices/30/pdf')
    expect(screen.getAllByRole('link', { name: /download/i })[0]).toHaveAttribute('download', 'INV1005KE.pdf')
    vi.unstubAllGlobals()
    await user.keyboard('{Escape}')
    // issued invoices are not editable
    expect(screen.queryByRole('button', { name: 'Add line' })).not.toBeInTheDocument()
  })

  it('labels a draft B/F as provisional', async () => {
    mocked.mockImplementation(async () => ({ ...invoice, number: null, status: 'draft', bf_provisional: true, payments: [] }))
    renderInvoice()
    expect(await screen.findByRole('heading', { name: 'Draft invoice' })).toBeInTheDocument()
    expect(screen.getByText('Balance B/F (provisional)')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add line' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Void' })).not.toBeInTheDocument()
  })

  it('edits a draft line with a PATCH that lets the server recompute quantity × rate', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string) => {
      if (path === '/invoices/30') return { ...invoice, number: null, status: 'draft', bf_provisional: true, payments: [] }
      if (path === '/invoice-lines/2') return invoice.lines[1]
      throw new Error(`unexpected ${path}`)
    })
    renderInvoice()
    await user.click(await screen.findByRole('button', { name: /^Edit Water/ }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit line' })
    expect(within(dialog).getByRole('textbox', { name: 'Amount' })).toHaveValue('')
    const qty = within(dialog).getByRole('textbox', { name: 'Quantity' })
    await user.clear(qty)
    await user.type(qty, '13')
    expect(dialog).toHaveTextContent('quantity × rate = KSh 2,340.00')
    await user.click(within(dialog).getByRole('button', { name: 'Save line' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/invoice-lines/2', {
        method: 'PATCH',
        json: { description: 'Water (Prev: 127, Curr: 139) 12 m³ @ 180.00 KSh/m³', quantity: '13.00', rate: '180.00' },
      }),
    )
  })

  it('warns on the void form of a final invoice only', async () => {
    const user = userEvent.setup()
    const warning = /This is the final invoice\. Move-out charges, the final water bill and the deposit applied on it are reversed and cannot be billed again\./
    const view = renderInvoice()
    await user.click(await screen.findByRole('button', { name: 'Void' }))
    expect(within(await screen.findByRole('dialog', { name: 'Void invoice INV1005KE' })).queryByText(warning)).not.toBeInTheDocument()
    view.unmount()

    const base = mocked.getMockImplementation()!
    mocked.mockImplementation(async (path: string, init?: unknown) => (path === '/invoices/30' ? { ...invoice, kind: 'final' } : base(path, init as never)))
    renderInvoice()
    await user.click(await screen.findByRole('button', { name: 'Void' }))
    const dialog = await screen.findByRole('dialog', { name: 'Void invoice INV1005KE' })
    expect(within(dialog).getByText(warning)).toBeInTheDocument()
  })

  it('voids with a reason', async () => {
    const user = userEvent.setup()
    const invalidate = vi.spyOn(QueryClient.prototype, 'invalidateQueries')
    renderInvoice()
    await user.click(await screen.findByRole('button', { name: 'Void' }))
    const dialog = await screen.findByRole('dialog', { name: 'Void invoice INV1005KE' })
    await user.click(within(dialog).getByRole('button', { name: 'Void invoice' }))
    expect(await within(dialog).findByText('Say why the invoice is being voided')).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/invoices/30/void', expect.anything())

    await user.type(within(dialog).getByRole('textbox', { name: /reason/i }), '  Billed the wrong unit ')
    await user.click(within(dialog).getByRole('button', { name: 'Void invoice' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/invoices/30/void', { method: 'POST', json: { reason: 'Billed the wrong unit' } }))
    expect(await screen.findByText('This invoice is void')).toBeInTheDocument()
    const keys = invalidate.mock.calls.map(([f]) => JSON.stringify(f?.queryKey))
    for (const key of [['invoices'], ['billing-run'], ['tenancy', 7], ['tenant', 42]]) expect(keys).toContain(JSON.stringify(key))
    invalidate.mockRestore()
  })

  it('explains why an invoice with payments cannot be voided', async () => {
    const user = userEvent.setup()
    voidResult = () => {
      throw new ApiError(409, 'invoice_has_payments')
    }
    renderInvoice()
    await user.click(await screen.findByRole('button', { name: 'Void' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByRole('textbox', { name: /reason/i }), 'Duplicate')
    await user.click(within(dialog).getByRole('button', { name: 'Void invoice' }))
    expect(await screen.findByText(/has payments against it and cannot be voided/)).toBeInTheDocument()
  })

  it('explains that only an admin can void an invoice with a late payment penalty', async () => {
    const user = userEvent.setup()
    voidResult = () => {
      throw new ApiError(403, 'penalty_void_admin_only')
    }
    renderInvoice()
    await user.click(await screen.findByRole('button', { name: 'Void' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByRole('textbox', { name: /reason/i }), 'Duplicate')
    await user.click(within(dialog).getByRole('button', { name: 'Void invoice' }))
    expect(await screen.findByText('Only an admin can void an invoice that has a late payment penalty.')).toBeInTheDocument()
  })
  it('records a payment against the open invoice for its tenancy, prefilled with the balance due', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string, init?: { json?: unknown }) => {
      if (path === '/invoices/30') return invoice
      if (path === '/payments') return { id: 51, amount: ((init?.json ?? {}) as { amount?: string }).amount, tenant_name: 'Steve Otieno' }
      throw new Error(`unexpected ${path}`)
    })
    renderInvoice()
    await user.click(await screen.findByRole('button', { name: 'Record payment' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('textbox', { name: 'Tenant' })).toHaveValue('Steve Otieno · A1001')
    expect(within(dialog).getByRole('textbox', { name: /amount/i })).toHaveValue('10660.00')
    await user.type(within(dialog).getByRole('textbox', { name: /reference/i }), 'QKX99ZZZ')
    await user.click(within(dialog).getByRole('button', { name: /record payment/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/payments', expect.objectContaining({ method: 'POST', json: expect.objectContaining({ tenancy_id: 7, amount: '10660.00' }) })),
    )
  })

  it('offers no payment action once the invoice is paid', async () => {
    mocked.mockImplementation(async (path: string) => {
      if (path === '/invoices/30') return { ...invoice, paid: '20660.00', balance_due: '0.00' }
      throw new Error(`unexpected ${path}`)
    })
    renderInvoice()
    expect(await screen.findByRole('button', { name: 'Void' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Record payment' })).not.toBeInTheDocument()
  })
})
