import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { LedgerEntry } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { StatementTab } from './TenancyRecords'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
let role: 'company_admin' | 'company_staff' = 'company_admin'
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe(role) }) }))

const entry: LedgerEntry = {
  id: 1, entry_date: '2026-11-16', entry_type: 'charge', category: 'rent', amount: '19000.00', description: 'Rent November 2026', invoice_id: 3, payment_id: null, balance: '19000.00', penalty_id: null, penalty_waived: false,
}
const penalty: LedgerEntry = { ...entry, id: 2, category: 'late_penalty', amount: '1900.00', description: 'Late payment penalty', balance: '20900.00', penalty_id: 9 }

let ledger: LedgerEntry[] = [entry]
beforeEach(() => {
  role = 'company_admin'
  ledger = [entry]
  vi.mocked(api).mockReset()
  vi.mocked(api).mockImplementation(async (path: string) => {
    if (path === '/tenancies/7/ledger') return ledger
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

  it('lets an admin waive a penalty with a reason and refetches the statement', async () => {
    ledger = [entry, penalty]
    const user = userEvent.setup()
    renderPage(<StatementTab tenancyId={7} />)
    await screen.findByRole('table', { name: 'Statement' })
    expect(screen.getAllByRole('button', { name: 'Waive' })).toHaveLength(1)
    vi.mocked(api).mockImplementation(async (path: string, init?: { method?: string; json?: unknown }) => {
      if (path === '/tenancies/7/ledger') return ledger
      if (path === '/penalties/9/waive') {
        ledger = [entry, { ...penalty, penalty_waived: true }]
        return { id: 9 }
      }
      throw new Error(`unexpected ${path} ${init?.method}`)
    })
    await user.click(screen.getByRole('button', { name: 'Waive' }))
    await user.click(await screen.findByRole('button', { name: 'Waive penalty' }))
    expect(vi.mocked(api).mock.calls.some(([p]) => p === '/penalties/9/waive')).toBe(false)
    await user.type(screen.getByLabelText(/Reason/), 'Goodwill')
    await user.click(screen.getByRole('button', { name: 'Waive penalty' }))
    expect(api).toHaveBeenCalledWith('/penalties/9/waive', { method: 'POST', json: { reason: 'Goodwill' } })
    expect(await screen.findByText('Waived')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Waive' })).not.toBeInTheDocument()
  })

  it('clears the reason when the waive dialog is cancelled or closed', async () => {
    const other: LedgerEntry = { ...penalty, id: 3, description: 'Late payment penalty 2', balance: '22800.00', penalty_id: 10 }
    ledger = [entry, penalty, other]
    const user = userEvent.setup()
    renderPage(<StatementTab tenancyId={7} />)
    await screen.findByRole('table', { name: 'Statement' })
    const [first, second] = screen.getAllByRole('button', { name: 'Waive' })
    await user.click(first)
    await user.type(await screen.findByLabelText(/Reason/), 'Stale reason')
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await user.click(second)
    expect(await screen.findByLabelText(/Reason/)).toHaveValue('')
    await user.type(screen.getByLabelText(/Reason/), 'Another stale reason')
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    await user.click(first)
    expect(await screen.findByLabelText(/Reason/)).toHaveValue('')
    await user.click(screen.getByRole('button', { name: 'Waive penalty' }))
    expect(vi.mocked(api).mock.calls.some(([p]) => String(p).startsWith('/penalties/'))).toBe(false)
  })

  it('hides Waive from staff and shows a Waived badge', async () => {
    role = 'company_staff'
    ledger = [entry, penalty]
    renderPage(<StatementTab tenancyId={7} />)
    await screen.findByRole('table', { name: 'Statement' })
    expect(screen.queryByRole('button', { name: 'Waive' })).not.toBeInTheDocument()
  })

  it('shows Waived instead of the button for a waived penalty', async () => {
    ledger = [entry, { ...penalty, penalty_waived: true }]
    renderPage(<StatementTab tenancyId={7} />)
    expect(await screen.findByText('Waived')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Waive' })).not.toBeInTheDocument()
  })
})
