import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { MeOut, PayrollLoanRow, PayrollPropertyRow, PayrollSummaryRow } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { ReportsPage } from './ReportsPage'

let current: MeOut
let permissions: string[] = []
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))
vi.mock('../../dates', async (orig) => ({ ...(await orig<typeof import('../../dates')>()), todayISO: () => '2026-12-22' }))

const mocked = vi.mocked(api)
const money = { gross: '100000.00', nssf: '6000.00', shif: '2750.00', levy: '1500.00', paye: '15000.00', other_deductions: '500.00', net: '74250.00', employer_nssf: '6000.00', employer_levy: '1500.00' }
const summary: PayrollSummaryRow[] = [{ month: 11, headcount: 3, ...money }]
const byProperty: PayrollPropertyRow[] = [{ property_id: null, property: 'Head office', headcount: 2, ...money }]
const loans: PayrollLoanRow[] = [
  { loan_id: 1, employee_id: 4, employee_number: 'EMP0004', employee_name: 'Jane Wambui', kind: 'loan', start_month: '2026-10-01', principal: '12000.00', instalment: '2000.00', recovered: '4000.00', balance: '8000.00' },
]

beforeEach(() => {
  current = makeMe('company_admin', false, true)
  permissions = []
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/roles/mine') return { permissions }
    if (path === '/payroll/reports/summary?year=2026') return summary
    if (path === '/payroll/reports/by-property?year=2026&month=12') return byProperty
    if (path === '/payroll/reports/loans') return loans
    if (path === '/properties') return []
    if (path.startsWith('/reports/')) return []
    throw new Error(`unexpected ${path}`)
  })
})

const renderReports = (path = '/reports') =>
  renderPage(
    <Routes>
      <Route path="/reports" element={<ReportsPage />} />
    </Routes>,
    path,
  )

describe('payroll reports on the Reports page', () => {
  it('lists the three payroll reports when HR is on and the user holds payroll.view', async () => {
    renderReports()
    expect(await screen.findByRole('tab', { name: 'Payroll summary' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Payroll by property' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Staff loans' })).toBeInTheDocument()
  })

  it('hides them when HR is off', async () => {
    current = makeMe('company_admin', false, false)
    renderReports()
    await screen.findByRole('tab', { name: 'Arrears' })
    expect(screen.queryByRole('tab', { name: 'Payroll summary' })).not.toBeInTheDocument()
  })

  it('hides them without payroll.view', async () => {
    current = makeMe('company_staff', false, true)
    permissions = ['reports.view', 'hr.view']
    renderReports()
    await screen.findByRole('tab', { name: 'Arrears' })
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/roles/mine'))
    expect(screen.queryByRole('tab', { name: 'Payroll summary' })).not.toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Staff loans' })).not.toBeInTheDocument()
  })

  it('shows the payroll summary for the year with a PDF preview', async () => {
    const user = userEvent.setup()
    renderReports('/reports?tab=payroll-summary')
    const table = await screen.findByRole('table', { name: 'Payroll summary' })
    const row = within(table).getByText('November 2026').closest('tr')!
    expect(within(row).getByText('100,000.00')).toBeInTheDocument()
    expect(within(row).getByText('74,250.00')).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/payroll/reports/summary?year=2026')
    expect(screen.getByRole('button', { name: 'Preview PDF' })).toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Staff loans' }))
    expect(await screen.findByText('Jane Wambui')).toBeInTheDocument()
  })

  it('shows payroll by property for a month, and open loans with balances', async () => {
    renderReports('/reports?tab=payroll-property')
    const table = await screen.findByRole('table', { name: 'Payroll by property' })
    expect(within(table).getByText('Head office')).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/payroll/reports/by-property?year=2026&month=12')
  })

  it('lists staff loans with the balance', async () => {
    renderReports('/reports?tab=payroll-loans')
    const row = (await screen.findByText('Jane Wambui')).closest('tr')!
    expect(within(row).getByText('8,000.00')).toBeInTheDocument()
    expect(within(row).getByText('EMP0004')).toBeInTheDocument()
  })
})
