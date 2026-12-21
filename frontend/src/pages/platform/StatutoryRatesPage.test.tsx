import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import type { StatutoryRate } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { StatutoryRatesPage } from './StatutoryRatesPage'

vi.unmock('../../ui/confirm')
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe('company_admin', true) }) }))
vi.mock('../../dates', async (orig) => ({ ...(await orig<typeof import('../../dates')>()), todayISO: () => '2026-12-22' }))

const mocked = vi.mocked(api)

const rate = (o: Partial<StatutoryRate>): StatutoryRate => ({
  id: 1, effective_from: '2026-07-01',
  paye_bands: [{ upto: '24000.00', rate: '0.10000' }, { upto: null, rate: '0.30000' }],
  personal_relief: '2400.00', disability_exemption: '150000.00', nssf_rate: '0.06000', nssf_lel: '9000.00', nssf_uel: '108000.00',
  shif_rate: '0.02750', shif_min: '300.00', shif_cap: null, levy_employee_rate: '0.01500', levy_employer_rate: '0.01500',
  pension_cap: '30000.00', insurance_relief_rate: '0.15000', insurance_relief_cap: '5000.00',
  nssf_deductible: true, shif_deductible: true, levy_deductible: true, notes: null, rate_in_use: false, ...o,
})
let rates: StatutoryRate[]

beforeEach(() => {
  rates = [rate({ id: 2, effective_from: '2027-01-01', personal_relief: '2500.00' }), rate({ id: 1, rate_in_use: true })]
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/platform/statutory-rates') return rates
    return undefined
  })
})

describe('StatutoryRatesPage', () => {
  it('lists rate sets with effective dates and marks the one in use now', async () => {
    renderPage(<StatutoryRatesPage />)
    const jul = (await screen.findByText('1 Jul 2026')).closest('tr')!
    const jan = screen.getByText('1 Jan 2027').closest('tr')!
    for (const h of ['#', 'Effective from', 'Personal relief', 'NSSF %', 'SHIF %', 'Housing levy %', 'Status'])
      expect(screen.getByRole('columnheader', { name: h })).toBeInTheDocument()
    expect(within(jul).getByText('Current')).toBeInTheDocument()
    expect(within(jan).getByText('Upcoming')).toBeInTheDocument()
    expect(within(jan).getByText('2,500.00')).toBeInTheDocument()
    expect(within(jul).getByText('6')).toBeInTheDocument()
  })

  it('disables edit with "In use" for a rate set an approved run used', async () => {
    renderPage(<StatutoryRatesPage />)
    const jul = (await screen.findByText('1 Jul 2026')).closest('tr')!
    expect(within(jul).getByRole('button', { name: /^Edit/ })).toBeDisabled()
    expect(within(jul).getByText(/in use/i)).toBeInTheDocument()
    expect(within(screen.getByText('1 Jan 2027').closest('tr')!).getByRole('button', { name: /^Edit/ })).toBeEnabled()
  })

  it('refuses a new rate set whose last PAYE band is not open', async () => {
    const user = userEvent.setup()
    renderPage(<StatutoryRatesPage />)
    await screen.findByText('1 Jul 2026')
    await user.click(screen.getByRole('button', { name: 'Add rates' }))
    await user.type(await screen.findByLabelText('Effective from'), '2027-07-01')
    await user.type(screen.getByLabelText('Band 2 up to'), '90000')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText(/last band must be open/i)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/platform/statutory-rates', expect.objectContaining({ method: 'POST' }))
  })

  it('adds a rate set, prefilled from the latest, after confirming', async () => {
    const user = userEvent.setup()
    renderPage(<StatutoryRatesPage />)
    await screen.findByText('1 Jul 2026')
    await user.click(screen.getByRole('button', { name: 'Add rates' }))
    expect(await screen.findByLabelText('Personal relief')).toHaveValue('2500.00')
    expect(screen.getByLabelText('NSSF rate (%)')).toHaveValue('6')
    await user.type(screen.getByLabelText('Effective from'), '2027-07-01')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(mocked).not.toHaveBeenCalledWith('/platform/statutory-rates', expect.objectContaining({ method: 'POST' }))
    await user.click(await screen.findByRole('button', { name: 'Create rates' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/platform/statutory-rates', expect.objectContaining({ method: 'POST' })))
    const body = (mocked.mock.calls.find((c) => (c[1] as { method?: string } | undefined)?.method === 'POST')![1] as { json: Record<string, unknown> }).json
    expect(body).toMatchObject({
      effective_from: '2027-07-01', nssf_rate: '0.06000', shif_rate: '0.02750', shif_cap: null, personal_relief: '2500.00',
      paye_bands: [{ upto: '24000.00', rate: '0.10000' }, { upto: null, rate: '0.30000' }],
    })
  })

  it('saves an edit with PUT after confirming, and reports a 409 rate_in_use', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string, opts?: { method?: string }) => {
      if (path === '/platform/statutory-rates' && !opts) return rates
      if (opts?.method === 'PUT') throw new ApiError(409, 'rate_in_use')
      return undefined
    })
    renderPage(<StatutoryRatesPage />)
    const jan = (await screen.findByText('1 Jan 2027')).closest('tr')!
    await user.click(within(jan).getByRole('button', { name: /^Edit/ }))
    const relief = await screen.findByLabelText('Personal relief')
    await user.clear(relief)
    await user.type(relief, '2600')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await user.click(await screen.findByRole('button', { name: 'Save rates' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/platform/statutory-rates/2', expect.objectContaining({ method: 'PUT', json: expect.objectContaining({ personal_relief: '2600.00' }) })),
    )
    expect(await screen.findByText(/already used by an approved payroll run/i)).toBeInTheDocument()
  })
})
