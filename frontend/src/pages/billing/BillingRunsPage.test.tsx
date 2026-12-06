import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { BillingRunSummary } from '../../api/types'
import { nextMonthISO } from '../../dates'
import { makeMe, renderPage } from '../../test/render'
import { BillingRunsPage } from './BillingRunsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const runs: BillingRunSummary[] = [
  { id: 2, period: '2026-12-01', status: 'issued', created_at: '2026-11-25T08:00:00Z', issued_at: '2026-11-25T09:00:00Z', invoice_count: 14, charges: '298400.00' },
]

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/billing-runs') return runs
    throw new Error(`unexpected ${path}`)
  })
})

describe('BillingRunsPage', () => {
  it('lists runs and generates a run for next month', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (path === '/billing-runs' && init?.method === 'POST') return { ...runs[0], id: 3, period: nextMonthISO(), status: 'draft', properties: [], invoices: [], flag_count: 0, missing_count: 0, is_latest: true }
      if (path === '/billing-runs') return runs
      throw new Error(`unexpected ${path}`)
    })
    renderPage(<BillingRunsPage />)
    expect(await screen.findByRole('link', { name: 'December 2026' })).toHaveAttribute('href', '/billing/2')
    await user.click(screen.getByRole('button', { name: 'Generate run' }))
    const dialog = await screen.findByRole('dialog', { name: 'Generate billing run' })
    await user.click(within(dialog).getByRole('button', { name: 'Generate drafts' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/billing-runs', { method: 'POST', json: { period: nextMonthISO() } }))
  })

  it('shows a run_exists error under the month', async () => {
    const user = userEvent.setup()
    const { ApiError } = await vi.importActual<typeof import('../../api/client')>('../../api/client')
    mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (init?.method === 'POST') throw new ApiError(409, 'run_exists')
      if (path === '/billing-runs') return runs
      throw new Error(`unexpected ${path}`)
    })
    renderPage(<BillingRunsPage />)
    await user.click(await screen.findByRole('button', { name: 'Generate run' }))
    const dialog = await screen.findByRole('dialog', { name: 'Generate billing run' })
    await user.click(within(dialog).getByRole('button', { name: 'Generate drafts' }))
    expect(await within(dialog).findByText('A billing run for that month already exists.')).toBeInTheDocument()
  })
})
