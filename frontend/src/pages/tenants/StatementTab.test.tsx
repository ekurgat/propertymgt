import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { LedgerEntry } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { StatementTab } from './TenancyRecords'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const entry: LedgerEntry = {
  id: 1, entry_date: '2026-11-16', entry_type: 'charge', category: 'rent', amount: '19000.00', description: 'Rent November 2026', invoice_id: 3, payment_id: null, balance: '19000.00',
}

beforeEach(() => {
  vi.mocked(api).mockReset()
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path === '/tenancies/7/ledger') return [entry]
    throw new Error(`unexpected ${path}`)
  })
  vi.mocked(apiBlob).mockReset()
  vi.mocked(apiBlob).mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'statement-A1001.pdf' })
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:statement'), revokeObjectURL: vi.fn() }))
})
afterEach(() => vi.unstubAllGlobals())

describe('StatementTab', () => {
  it('previews the statement of account as a PDF', async () => {
    const user = userEvent.setup()
    renderPage(<StatementTab tenancyId={7} />)
    expect(await screen.findByRole('table', { name: 'Statement' })).toHaveTextContent('Rent November 2026')
    await user.click(screen.getByRole('button', { name: 'Preview PDF' }))
    expect(await screen.findByTitle('Statement of account PDF')).toHaveAttribute('src', 'blob:statement')
    expect(apiBlob).toHaveBeenCalledWith('/tenancies/7/statement?format=pdf')
  })
})
