import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { PortalInvoices } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { invoiceDetail, invoiceRow } from './fixtures'
import { PortalInvoicesPage } from './PortalInvoicesPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe('tenant') }) }))

const mocked = vi.mocked(api)
let list: PortalInvoices
beforeEach(() => {
  list = {
    total_invoiced: '44400.00',
    total_paid: '41600.00',
    outstanding: '2800.00',
    invoices: [invoiceRow(), invoiceRow({ id: 29, number: 'INV1004KE', status: 'closed', period: '2026-11-01', balance_due: '-200.00' })],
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
    expect(stat('Total invoiced')).toHaveTextContent('KSh 44,400.00')
    expect(stat('Total paid')).toHaveTextContent('KSh 41,600.00')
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
    expect(summary).toHaveTextContent('New chargesKSh 20,300.00')
    expect(summary).toHaveTextContent('TotalKSh 20,100.00')
    expect(summary).toHaveTextContent('PaidKSh 20,100.00')
    expect(summary).toHaveTextContent('Balance dueKSh 0.00')
    expect(within(dialog).getByRole('link', { name: 'Download PDF' })).toHaveAttribute('href', '/api/portal/invoices/30/pdf')
    await user.click(within(dialog).getByRole('button', { name: 'Close' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('a new tenant sees an empty state', async () => {
    list = { total_invoiced: '0.00', total_paid: '0.00', outstanding: '0.00', invoices: [] }
    renderPage(<PortalInvoicesPage />, '/portal/invoices')
    expect(await screen.findByText('No invoices yet')).toBeInTheDocument()
    expect(screen.queryByRole('textbox', { name: 'Search invoices' })).not.toBeInTheDocument()
  })
})
