import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { PlatformCompany } from '../../api/types'
import { renderPage } from '../../test/render'
import { CompaniesPage } from './CompaniesPage'

vi.unmock('../../ui/confirm')
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
const mocked = vi.mocked(api)

const co = (o: Partial<PlatformCompany>): PlatformCompany => ({
  id: 5, name: 'Kilima Homes', status: 'active', email: null, phone: null, created_at: '2026-10-01T08:00:00+03:00', admin_email: 'a@b.co', hr_enabled: false, ...o,
})

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path.startsWith('/platform/companies?')) return [co({}), co({ id: 6, name: 'Elim Estates', hr_enabled: true })]
    return undefined
  })
})

describe('CompaniesPage HR & Payroll switch', () => {
  it('shows a HR & Payroll switch per company on the Active tab', async () => {
    const user = userEvent.setup()
    renderPage(<CompaniesPage />)
    await user.click(screen.getByRole('tab', { name: 'Active' }))
    expect(await screen.findByRole('switch', { name: 'HR & Payroll for Kilima Homes' })).not.toBeChecked()
    expect(screen.getByRole('switch', { name: 'HR & Payroll for Elim Estates' })).toBeChecked()
  })

  it('turns it on only after confirming', async () => {
    const user = userEvent.setup()
    renderPage(<CompaniesPage />)
    await user.click(screen.getByRole('tab', { name: 'Active' }))
    await user.click(await screen.findByRole('switch', { name: 'HR & Payroll for Kilima Homes' }))
    expect(mocked).not.toHaveBeenCalledWith('/platform/companies/5/hr', expect.anything())
    const dialog = await screen.findByRole('dialog', { name: 'Switch on HR & Payroll for Kilima Homes?' })
    await user.click(within(dialog).getByRole('button', { name: 'Switch on' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/platform/companies/5/hr', { method: 'POST', json: { enabled: true } }))
  })

  it('warns what turning it off hides', async () => {
    const user = userEvent.setup()
    renderPage(<CompaniesPage />)
    await user.click(screen.getByRole('tab', { name: 'Active' }))
    await user.click(await screen.findByRole('switch', { name: 'HR & Payroll for Elim Estates' }))
    const dialog = await screen.findByRole('dialog', { name: 'Switch off HR & Payroll for Elim Estates?' })
    expect(dialog).toHaveTextContent(/hides employees, payroll runs and payroll reports/i)
    expect(dialog).toHaveTextContent(/nothing is deleted/i)
    await user.click(within(dialog).getByRole('button', { name: 'Switch off' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/platform/companies/6/hr', { method: 'POST', json: { enabled: false } }))
  })
})
