import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { MeOut, MyPayslip } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { MyPayslipsPage } from './MyPayslipsPage'

let current: MeOut
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))
const mocked = vi.mocked(api)

const slips: MyPayslip[] = [
  { line_id: 31, run_id: 5, year: 2026, month: 12, kind: 'regular', sequence: 1, gross: '30000.00', net: '26194.00' },
  { line_id: 30, run_id: 4, year: 2026, month: 11, kind: 'supplementary', sequence: 2, gross: '5000.00', net: '4500.00' },
]
let rows: MyPayslip[] = slips

beforeEach(() => {
  current = makeMe()
  rows = slips
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/my/payslips') return rows
    throw new Error(`unexpected ${path}`)
  })
  vi.mocked(apiBlob).mockResolvedValue({ blob: new Blob(['%PDF'], { type: 'application/pdf' }), filename: 'Payslip.pdf' } as never)
})

describe('MyPayslipsPage', () => {
  it('lists own payslips with month, payroll, gross and net', async () => {
    renderPage(<MyPayslipsPage />)
    const dec = (await screen.findByText('December 2026')).closest('tr')!
    expect(within(dec).getByText('Regular')).toBeInTheDocument()
    expect(within(dec).getByText('26,194.00')).toBeInTheDocument()
    const nov = screen.getByText('November 2026').closest('tr')!
    expect(within(nov).getByText('Supplementary 2')).toBeInTheDocument()
  })

  it('opens a payslip preview from the own-payslip address', async () => {
    const user = userEvent.setup()
    renderPage(<MyPayslipsPage />)
    await user.click(await screen.findByRole('button', { name: 'View payslip for December 2026' }))
    expect(await screen.findByRole('dialog', { name: /payslip: december 2026/i })).toBeInTheDocument()
    expect(vi.mocked(apiBlob).mock.calls[0]?.[0]).toBe('/my/payslips/31')
  })

  it('explains what to do when there are none', async () => {
    rows = []
    renderPage(<MyPayslipsPage />)
    expect(await screen.findByText('No payslips yet')).toBeInTheDocument()
  })
})
