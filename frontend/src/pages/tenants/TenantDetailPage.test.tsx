import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { TenantDetail } from '../../api/types'
import { todayISO } from '../../dates'
import { makeMe, renderPage } from '../../test/render'
import { TenantDetailPage } from './TenantDetailPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const tenant: TenantDetail = {
  id: 42, title: 'Mr', full_name: 'Steve Otieno', email: 'steve@example.com', phone: '0712000000', id_number: null,
  emergency_name: null, emergency_phone: null, vehicles: [], has_portal_account: false,
  tenancies: [{
    id: 7, tenant_id: 42, unit_id: 10, unit_label: 'A1', property_id: 1, property_name: 'Elim Springs',
    start_date: '2026-11-16', end_date: null, monthly_rent: '19000.00', deposit_amount: '19000.00', account_number: 'A1001',
    status: 'active', charges: [{ id: 1, category: 'internet', name: 'Internet', amount: '2000.00' }], balance: '-500.00', deposit_held: '19000.00', agreement: null,
  }],
}

beforeEach(() => {
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/tenants/42') return tenant
    if (path === '/tenancies/7/end') return { tenancy: { ...tenant.tenancies[0], status: 'ended' }, final_invoice_id: 3, final_invoice_number: 'INV1002KE', deposit_applied: '19000.00' }
    return []
  })
})

describe('TenantDetailPage', () => {
  it('shows the balance as credit and ends the tenancy', async () => {
    const user = userEvent.setup()
    renderPage(
      <Routes>
        <Route path="/tenants/:id" element={<TenantDetailPage />} />
      </Routes>,
      '/tenants/42',
    )
    expect(await screen.findByRole('heading', { name: 'Mr Steve Otieno' })).toBeInTheDocument()
    expect(screen.getAllByText('KSh 500.00 CR')[0]).toHaveAttribute('data-tone', 'credit')

    await user.click(screen.getByRole('button', { name: /end tenancy/i }))
    await user.type(await screen.findByLabelText(/final water reading/i), '130')
    expect(screen.getByRole('radio', { name: 'Deduct from the deposit' })).toBeChecked()
    await user.click(screen.getByRole('button', { name: 'End tenancy now' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/tenancies/7/end', {
        method: 'POST',
        json: { end_date: todayISO(), final_reading: '130.00', apply_deposit: true },
      }),
    )
    expect(await screen.findByText(/final invoice INV1002KE issued/i)).toBeInTheDocument()
  })
  it('offers the portal invite only to a tenant who has not signed up', async () => {
    const view = (t: TenantDetail) => {
      mocked.mockImplementation(async (path: string) => (path === '/tenants/42' ? t : []))
      return renderPage(
        <Routes>
          <Route path="/tenants/:id" element={<TenantDetailPage />} />
        </Routes>,
        '/tenants/42',
      )
    }
    const first = view(tenant)
    expect(await screen.findByRole('button', { name: 'Invite to portal' })).toBeInTheDocument()
    first.unmount()
    view({ ...tenant, has_portal_account: true })
    expect(await screen.findByRole('heading', { name: 'Mr Steve Otieno' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Invite to portal' })).not.toBeInTheDocument()
  })
  it('records a payment for the shown tenancy from the header', async () => {
    const user = userEvent.setup()
    const owing = { ...tenant, tenancies: [{ ...tenant.tenancies[0], balance: '4200.00' }] }
    mocked.mockImplementation(async (path: string) => {
      if (path === '/tenants/42') return owing
      if (path === '/payments') return { id: 60, amount: '4200.00', tenant_name: 'Steve Otieno' }
      return []
    })
    renderPage(
      <Routes>
        <Route path="/tenants/:id" element={<TenantDetailPage />} />
      </Routes>,
      '/tenants/42',
    )
    await user.click(await screen.findByRole('button', { name: 'Record payment' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByRole('textbox', { name: 'Tenant' })).toHaveValue('Steve Otieno · A1001')
    expect(within(dialog).getByRole('textbox', { name: /amount/i })).toHaveValue('4200.00')
    await user.type(within(dialog).getByRole('textbox', { name: /reference/i }), 'QKX55AAA')
    await user.click(within(dialog).getByRole('button', { name: /record payment/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/payments', expect.objectContaining({ method: 'POST', json: expect.objectContaining({ tenancy_id: 7, amount: '4200.00' }) })),
    )
  })
  it('refunds only up to the credit and applies the deposit held', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string) => {
      if (path === '/tenants/42') return tenant
      if (path === '/tenancies/7/apply-deposit') return { id: 1, amount: '-5000.00', balance: '-5500.00' }
      if (path === '/tenancies/7/refund') return { id: 2, amount: '500.00', balance: '0.00' }
      return []
    })
    renderPage(
      <Routes>
        <Route path="/tenants/:id" element={<TenantDetailPage />} />
      </Routes>,
      '/tenants/42',
    )
    await user.click(await screen.findByRole('button', { name: 'Refund' }))
    let dialog = await screen.findByRole('dialog', { name: 'Record refund' })
    const amount = within(dialog).getByRole('textbox', { name: /amount/i })
    expect(amount).toHaveValue('500.00')
    expect(within(dialog).getByRole('textbox', { name: /reason/i })).toHaveAttribute('placeholder', 'Credit returned by M-Pesa')
    await user.clear(amount)
    await user.type(amount, '600')
    await user.type(within(dialog).getByRole('textbox', { name: /reason/i }), 'Overpaid')
    await user.click(within(dialog).getByRole('button', { name: 'Record refund' }))
    expect(await within(dialog).findByText(/at most the credit of KSh 500.00/)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/tenancies/7/refund', expect.anything())
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))

    await user.click(screen.getByRole('button', { name: 'Apply deposit' }))
    dialog = await screen.findByRole('dialog', { name: 'Apply deposit' })
    const applied = within(dialog).getByRole('textbox', { name: /amount/i })
    expect(applied).toHaveValue('19000.00')
    await user.clear(applied)
    await user.type(applied, '5000')
    await user.click(within(dialog).getByRole('button', { name: 'Apply deposit' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/tenancies/7/apply-deposit', { method: 'POST', json: { amount: '5000.00' } }))
  })
  it('offers no refund while the tenant owes, and no deposit action without a deposit held', async () => {
    const owing = { ...tenant, tenancies: [{ ...tenant.tenancies[0], balance: '4200.00', deposit_held: '0.00' }] }
    mocked.mockImplementation(async (path: string) => (path === '/tenants/42' ? owing : []))
    renderPage(
      <Routes>
        <Route path="/tenants/:id" element={<TenantDetailPage />} />
      </Routes>,
      '/tenants/42',
    )
    expect(await screen.findByRole('heading', { name: 'Mr Steve Otieno' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Refund' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Apply deposit' })).not.toBeInTheDocument()
  })
})
