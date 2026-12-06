import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { TenancyInvoice } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { InvoicesTab } from './TenancyRecords'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const invoice: TenancyInvoice = {
  id: 30, number: 'INV1005KE', kind: 'monthly', period: '2026-11-01', billed_on: '2026-10-27', due_on: '2026-11-06', status: 'open',
  charges: '19000.00', balance_bf: '0.00', total: '19000.00', paid: '0.00', balance_due: '19000.00',
}

beforeEach(() => {
  vi.mocked(api).mockReset()
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path === '/tenancies/7/invoices') return [invoice]
    throw new Error(`unexpected ${path}`)
  })
  vi.mocked(apiBlob).mockReset()
  vi.mocked(apiBlob).mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'INV1005KE.pdf' })
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:invoice'), revokeObjectURL: vi.fn() }))
})
afterEach(() => vi.unstubAllGlobals())

describe('InvoicesTab', () => {
  it('previews an invoice PDF in a modal before it can be downloaded', async () => {
    const user = userEvent.setup()
    renderPage(<InvoicesTab tenancyId={7} />)
    await user.click(await screen.findByRole('button', { name: 'Invoice INV1005KE PDF' }))
    expect(await screen.findByTitle('Invoice INV1005KE PDF')).toHaveAttribute('src', 'blob:invoice')
    expect(apiBlob).toHaveBeenCalledWith('/invoices/30/pdf')
    expect(screen.getAllByRole('link', { name: /download/i })[0]).toHaveAttribute('download', 'INV1005KE.pdf')
  })
})
