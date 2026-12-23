import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { MeOut, PayrollRun } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { PayrollRunsPage } from './PayrollRunsPage'

let current: MeOut
let permissions: string[] = []
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))
const mocked = vi.mocked(api)

const run = (o: Partial<PayrollRun>): PayrollRun => ({
  id: 9, year: 2026, month: 11, kind: 'regular', sequence: 1, status: 'approved', statutory_rate_id: 1,
  totals: { headcount: 12, gross: '640000.00', net: '512345.50' }, approved_at: '2026-11-28T10:00:00Z', created_at: '2026-11-25T10:00:00Z', ...o,
})
const runs = [run({}), run({ id: 10, month: 12, status: 'draft', totals: { headcount: 13, gross: '650000.00', net: '520000.00' }, approved_at: null }), run({ id: 11, month: 11, kind: 'supplementary', sequence: 2, status: 'paid', totals: null })]

beforeEach(() => {
  current = makeMe()
  permissions = []
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/roles/mine') return { permissions }
    if (path === '/payroll/runs' && init?.method === 'POST') return run({ id: 12, status: 'draft' })
    if (path === '/payroll/runs') return runs
    throw new Error(`unexpected ${path}`)
  })
})

describe('PayrollRunsPage', () => {
  it('lists runs with month, kind, status, headcount and net total', async () => {
    renderPage(<PayrollRunsPage />)
    const link = await screen.findByRole('link', { name: 'December 2026' })
    expect(link).toHaveAttribute('href', '/payroll/runs/10')
    for (const h of ['#', 'Month', 'Kind', 'Status', 'Employees', 'Net pay'])
      expect(screen.getByRole('columnheader', { name: h })).toBeInTheDocument()
    const dec = link.closest('tr')!
    expect(within(dec).getByText('Regular')).toBeInTheDocument()
    expect(within(dec).getByText('Draft')).toBeInTheDocument()
    expect(within(dec).getByText('13')).toBeInTheDocument()
    expect(within(dec).getByText('520,000.00')).toBeInTheDocument()
    const nov = screen.getAllByRole('link', { name: 'November 2026' })[0].closest('tr')!
    expect(within(nov).getByText('Approved')).toBeInTheDocument()
    expect(within(nov).getByText('512,345.50')).toBeInTheDocument()
    const supp = screen.getAllByRole('link', { name: 'November 2026' })[1].closest('tr')!
    expect(within(supp).getByText('Supplementary')).toBeInTheDocument()
    expect(within(supp).getByText('Paid')).toBeInTheDocument()
    expect(screen.queryByText(/KSh/)).not.toBeInTheDocument()
  })

  it('starts a payroll for a month after confirming', async () => {
    const user = userEvent.setup()
    renderPage(<PayrollRunsPage />)
    await screen.findByRole('link', { name: 'December 2026' })
    await user.click(screen.getByRole('button', { name: 'New payroll' }))
    const dialog = await screen.findByRole('dialog', { name: 'New payroll' })
    await user.click(within(dialog).getByRole('button', { name: 'Create payroll' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/payroll/runs', expect.objectContaining({ method: 'POST', json: expect.objectContaining({ kind: 'regular', year: expect.any(Number), month: expect.any(Number) }) })),
    )
  })

  it('hides New payroll without payroll.run', async () => {
    current = makeMe('company_staff')
    permissions = ['payroll.view']
    renderPage(<PayrollRunsPage />)
    await screen.findByRole('link', { name: 'December 2026' })
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/roles/mine'))
    expect(screen.queryByRole('button', { name: 'New payroll' })).not.toBeInTheDocument()
  })
})


describe('PayrollRunsPage tabs', () => {
  it('keeps the tab in the URL', async () => {
    const user = userEvent.setup()
    renderPage(<PayrollRunsPage />, '/payroll?tab=p9')
    expect(await screen.findByRole('tab', { name: 'P9' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.queryByRole('link', { name: 'December 2026' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Runs' }))
    expect(await screen.findByRole('link', { name: 'December 2026' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Runs' })).toHaveAttribute('aria-selected', 'true')
  })

  it('opens the Returns tab from the URL', async () => {
    renderPage(<PayrollRunsPage />, '/payroll?tab=returns')
    expect(await screen.findByRole('tab', { name: 'Returns' })).toHaveAttribute('aria-selected', 'true')
  })
})
