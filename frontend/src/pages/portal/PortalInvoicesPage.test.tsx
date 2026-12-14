import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { PortalInvoices } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { invoiceDetail, invoiceRow, novRow } from './fixtures'
import { PortalInvoicesPage } from './PortalInvoicesPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe('tenant') }) }))

const mocked = vi.mocked(api)
let list: PortalInvoices
beforeEach(() => {
  list = {
    total_invoiced: '46200.00',
    total_paid: '43400.00',
    outstanding: '2800.00',
    invoices: [invoiceRow(), novRow],
  }
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/portal/invoices') return list
    if (path === '/portal/invoices/30') return invoiceDetail
    throw new Error(`unexpected ${path}`)
  })
})

const stat = (label: string) => screen.getByText(label, { selector: 'p' }).closest('.tenms-stat')!

describe('PortalInvoicesPage', () => {
  it('shows the summary cards and filters the list', async () => {
    const user = userEvent.setup()
    renderPage(<PortalInvoicesPage />, '/portal/invoices')
    expect(await screen.findByRole('link', { name: 'INV1005KE' })).toHaveAttribute('href', '/portal/invoices?invoice=30')
    expect(stat('Total invoiced')).toHaveTextContent('KSh 46,200.00')
    expect(stat('Total paid')).toHaveTextContent('KSh 43,400.00')
    expect(stat('Outstanding')).toHaveTextContent('KSh 2,800.00')
    await user.type(screen.getByRole('textbox', { name: 'Search invoices' }), 'november')
    expect(screen.queryByRole('link', { name: 'INV1005KE' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'INV1004KE' })).toBeInTheDocument()
    await user.clear(screen.getByRole('textbox', { name: 'Search invoices' }))
    await user.type(screen.getByRole('textbox', { name: 'Search invoices' }), 'zzz')
    expect(screen.getByText('No invoices match')).toBeInTheDocument()
  })

  it('opens the detail with lines, B/F to balance due, and the PDF link', async () => {
    const user = userEvent.setup()
    renderPage(<PortalInvoicesPage />, '/portal/invoices')
    await user.click(await screen.findByRole('link', { name: 'INV1005KE' }))
    const dialog = await screen.findByRole('dialog', { name: 'Invoice INV1005KE' })
    expect(mocked).toHaveBeenCalledWith('/portal/invoices/30')
    expect(within(dialog).getByText('Rent December 2026')).toBeInTheDocument()
    expect(within(dialog).getByText(/13\.00 m³ × KSh 100\.00/)).toBeInTheDocument()
    const summary = dialog.querySelector('.tenms-invoice-summary')!
    expect(summary).toHaveTextContent('Balance B/FKSh 200.00 CR')
    expect(summary).toHaveTextContent('New chargesKSh 23,100.00')
    expect(summary).toHaveTextContent('TotalKSh 22,900.00')
    expect(summary).toHaveTextContent('PaidKSh 20,100.00')
    expect(summary).toHaveTextContent('Balance dueKSh 2,800.00')
    vi.mocked(apiBlob).mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'INV1005KE.pdf' })
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:portal-invoice'), revokeObjectURL: vi.fn() }))
    await user.click(within(dialog).getByRole('button', { name: 'View PDF' }))
    expect(await screen.findByTitle('Invoice INV1005KE PDF')).toHaveAttribute('src', 'blob:portal-invoice')
    expect(apiBlob).toHaveBeenCalledWith('/portal/invoices/30/pdf')
    vi.unstubAllGlobals()
    await user.click(screen.getByRole('button', { name: /close pdf|close preview/i }))
    await user.click(within(dialog).getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('previews an invoice from the list, and offers a receipt only for a paid invoice', async () => {
    const user = userEvent.setup()
    renderPage(<PortalInvoicesPage />, '/portal/invoices')
    await screen.findByRole('table', { name: 'Your invoices' })
    // December still owes 2,800: no receipt; November is paid in full
    expect(screen.queryByRole('button', { name: 'Receipt for invoice INV1005KE' })).not.toBeInTheDocument()
    vi.mocked(apiBlob).mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'x.pdf' })
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:doc'), revokeObjectURL: vi.fn() }))
    await user.click(screen.getByRole('button', { name: 'Preview invoice INV1005KE' }))
    expect(await screen.findByTitle('Invoice INV1005KE PDF')).toHaveAttribute('src', 'blob:doc')
    expect(apiBlob).toHaveBeenCalledWith('/portal/invoices/30/pdf')
    await user.click(screen.getByRole('button', { name: /close pdf|close preview/i }))
    await user.click(screen.getByRole('button', { name: 'Receipt for invoice INV1004KE' }))
    expect(await screen.findByTitle('Receipt for INV1004KE PDF')).toBeInTheDocument()
    expect(apiBlob).toHaveBeenCalledWith('/portal/invoices/29/receipt')
    vi.unstubAllGlobals()
  })

  it('a new tenant sees an empty state', async () => {
    list = { total_invoiced: '0.00', total_paid: '0.00', outstanding: '0.00', invoices: [] }
    renderPage(<PortalInvoicesPage />, '/portal/invoices')
    expect(await screen.findByText('No invoices yet')).toBeInTheDocument()
    expect(screen.queryByRole('textbox', { name: 'Search invoices' })).not.toBeInTheDocument()
  })
})
