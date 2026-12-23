import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { MeOut, PayrollRun } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { confirmAction } from '../../ui/confirm'
import { P9Tab } from './P9Tab'
import type { P9Row } from './returns'

let current: MeOut
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))
vi.mock('../../ui/tableExport', async (orig) => ({ ...(await orig<typeof import('../../ui/tableExport')>()), downloadBlob: vi.fn() }))
vi.mock('../../ui/confirm', () => ({ confirmAction: vi.fn() }))
const confirm = vi.mocked(confirmAction)
const mocked = vi.mocked(api)
const blob = vi.mocked(apiBlob)

const thisYear = new Date().getFullYear()
// the tab's default year depends on the month: pin it to June (Date only, so timers keep running)
vi.useFakeTimers({ toFake: ['Date'], now: new Date(thisYear, 5, 15) })
const run = (o: Partial<PayrollRun>): PayrollRun => ({
  id: 9, year: thisYear, month: 3, kind: 'regular', sequence: 1, status: 'approved', statutory_rate_id: 1,
  totals: null, approved_at: '2026-03-28T10:00:00Z', created_at: '2026-03-25T10:00:00Z', ...o,
})
let runs: PayrollRun[]
let rows: P9Row[]
let permissions: string[]
let noEmail: { employee_id: number; number: string | null; name: string }[]

beforeEach(() => {
  current = makeMe()
  permissions = []
  noEmail = [{ employee_id: 8, number: 'E008', name: 'Peter Kimani' }]
  runs = [run({}), run({ id: 8, year: thisYear - 1, month: 12 })]
  rows = [
    { employee_id: 7, number: 'E007', name: 'Jane Wanjiru', gross: '600000.00', chargeable: '540000.00', paye: '120000.00' },
    { employee_id: 8, number: null, name: 'Peter Kimani', gross: '300000.00', chargeable: '250000.00', paye: '40000.00' },
  ]
  mocked.mockReset()
  blob.mockReset()
  confirm.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/roles/mine') return { permissions }
    if (path === '/payroll/runs') return runs
    if (path.startsWith('/payroll/p9/email')) return { queued: 3, skipped: 2, skipped_no_email: noEmail.length, sending_later: 0, no_email: noEmail }
    if (path.startsWith('/payroll/p9?')) return rows
    throw new Error(`unexpected ${path} ${init?.method ?? ''}`)
  })
})

describe('P9Tab', () => {
  it('lists employees with year totals', async () => {
    renderPage(<P9Tab />)
    expect(await screen.findByText('Jane Wanjiru')).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith(`/payroll/p9?year=${thisYear}`)
    for (const h of ['#', 'Employee no.', 'Name', 'Gross', 'Chargeable pay', 'PAYE'])
      expect(screen.getByRole('columnheader', { name: h })).toBeInTheDocument()
    const row = screen.getByText('Jane Wanjiru').closest('tr')!
    expect(within(row).getByText('E007')).toBeInTheDocument()
    expect(within(row).getByText('600,000.00')).toBeInTheDocument()
    expect(within(row).getByText('540,000.00')).toBeInTheDocument()
    expect(within(row).getByText('120,000.00')).toBeInTheDocument()
    expect(screen.queryByText(/KSh/)).not.toBeInTheDocument()
  })

  it('downloads one card and all cards', async () => {
    blob.mockResolvedValue({ blob: new Blob(['x']), filename: 'P9.pdf' })
    const user = userEvent.setup()
    renderPage(<P9Tab />)
    await screen.findByText('Jane Wanjiru')
    await user.click(screen.getByRole('button', { name: 'Download P9 for Jane Wanjiru' }))
    await waitFor(() => expect(blob).toHaveBeenCalledWith(`/payroll/p9/7?year=${thisYear}`))
    await user.click(screen.getByRole('button', { name: 'Download all' }))
    await waitFor(() => expect(blob).toHaveBeenCalledWith(`/payroll/p9/all?year=${thisYear}`))
  })

  it('email asks for confirmation then reports the counts', async () => {
    const user = userEvent.setup()
    renderPage(<P9Tab />)
    await screen.findByText('Jane Wanjiru')
    await user.click(screen.getByRole('button', { name: 'Email P9s' }))
    expect(mocked.mock.calls.filter(([path]) => path.includes('/payroll/p9/email'))).toHaveLength(0)
    expect(confirm).toHaveBeenCalledWith(expect.objectContaining({ title: 'Email P9s?', confirm: 'Send P9s' }))
    confirm.mock.calls[0][0].onConfirm()
    await waitFor(() => expect(mocked).toHaveBeenCalledWith(`/payroll/p9/email?year=${thisYear}&resend=false`, { method: 'POST' }))
    expect(await screen.findByText('Queued 3, skipped 2 already sent, 1 without an email address: Peter Kimani')).toBeInTheDocument()
  })

  it('lists up to ten employees without an address, then "and N more"', async () => {
    noEmail = Array.from({ length: 12 }, (_, i) => ({ employee_id: 100 + i, number: null, name: `Person ${i + 1}` }))
    const user = userEvent.setup()
    renderPage(<P9Tab />)
    await screen.findByText('Jane Wanjiru')
    await user.click(screen.getByRole('button', { name: 'Email P9s' }))
    confirm.mock.calls[0][0].onConfirm()
    const names = Array.from({ length: 10 }, (_, i) => `Person ${i + 1}`).join(', ')
    expect(await screen.findByText(`Queued 3, skipped 2 already sent, 12 without an email address: ${names} and 2 more`)).toBeInTheDocument()
  })

  it('hides Email P9s without payroll.approve', async () => {
    current = makeMe('company_staff')
    renderPage(<P9Tab />)
    await screen.findByText('Jane Wanjiru')
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/roles/mine'))
    expect(screen.queryByRole('button', { name: 'Email P9s' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Download all' })).toBeInTheDocument()
  })

  it('shows the email button to staff holding payroll.approve', async () => {
    current = makeMe('company_staff')
    permissions = ['payroll.approve']
    renderPage(<P9Tab />)
    expect(await screen.findByRole('button', { name: 'Email P9s' })).toBeInTheDocument()
  })

  it('defaults to the latest year with approved runs when this year has none', async () => {
    runs = [run({ id: 8, year: thisYear - 1, month: 12 }), run({ id: 7, year: thisYear, month: 2, status: 'draft' })]
    renderPage(<P9Tab />)
    await screen.findByText('Jane Wanjiru')
    expect(mocked).toHaveBeenCalledWith(`/payroll/p9?year=${thisYear - 1}`)
    expect(mocked).not.toHaveBeenCalledWith(`/payroll/p9?year=${thisYear}`)
  })

  it('empty state when nobody has a P9 for the year', async () => {
    rows = []
    renderPage(<P9Tab />)
    expect(await screen.findByText('No P9 cards for this year')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Download all' })).not.toBeInTheDocument()
  })

  it('empty state without approved payroll', async () => {
    runs = [run({ status: 'draft' })]
    renderPage(<P9Tab />)
    expect(await screen.findByText('Approve a payroll to see P9 cards')).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith(expect.stringMatching(/^\/payroll\/p9\?/))
  })
})
