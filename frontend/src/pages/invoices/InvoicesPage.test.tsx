import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { InvoiceRow, Property } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { InvoicesPage } from './InvoicesPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const property: Property = { id: 1, name: 'Elim Springs', location: null, water_rate_override: null, is_active: true, unit_count: 2, occupied_count: 2 }
const row = (id: number, number: string | null, status: InvoiceRow['status'], due: string): InvoiceRow => ({
  id, number, kind: 'monthly', status, period: '2026-12-01', billed_on: '2026-11-25', due_on: '2026-12-05', billing_run_id: 2, tenancy_id: 5,
  account_number: 'A1001', tenant_id: 42, tenant_name: 'Steve Otieno', unit_id: 10, unit_label: 'A1', property_id: 1, property_name: 'Elim Springs',
  charges: '19500.00', balance_bf: '0.00', bf_provisional: false, total: '19500.00', paid: '0.00', balance_due: due,
})

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/properties') return [property]
    if (path.startsWith('/invoices')) return [row(30, 'INV1005KE', 'open', '10660.00'), row(31, 'INV1004KE', 'void', '19500.00')]
    throw new Error(`unexpected ${path}`)
  })
})

describe('InvoicesPage', () => {
  it('lists invoices; a void one owes nothing', async () => {
    renderPage(<InvoicesPage />)
    expect(await screen.findByRole('link', { name: 'INV1005KE' })).toHaveAttribute('href', '/invoices/30')
    expect(within(screen.getByRole('link', { name: 'INV1005KE' }).closest('tr')!).getByText('KSh 10,660.00')).toBeInTheDocument()
    const voidCells = within(screen.getByRole('link', { name: 'INV1004KE' }).closest('tr')!).getAllByRole('cell')
    expect(voidCells.at(-1)).toHaveTextContent('—')
    expect(mocked).toHaveBeenCalledWith('/invoices')
  })

  it('builds the filter query string', async () => {
    const user = userEvent.setup()
    renderPage(<InvoicesPage />)
    await screen.findByText('INV1005KE')
    await user.click(screen.getByRole('combobox', { name: 'Status' }))
    await user.click(await screen.findByRole('option', { name: 'Open', hidden: true }))
    await user.click(screen.getByRole('combobox', { name: 'Property' }))
    await user.click(await screen.findByRole('option', { name: 'Elim Springs', hidden: true }))
    await user.type(screen.getByRole('textbox', { name: 'Search invoices' }), 'A1')
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/invoices?status=open&property_id=1&q=A1'))
  })
})
