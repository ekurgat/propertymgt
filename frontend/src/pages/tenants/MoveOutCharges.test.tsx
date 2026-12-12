import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { MoveOutCharge, TenancyOut, TenantDetail } from '../../api/types'
import { todayISO } from '../../dates'
import { makeMe, renderPage } from '../../test/render'
import { TenancyTab } from './TenancyTab'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe() }) }))

const mocked = vi.mocked(api)
const tenancy: TenancyOut = {
  id: 7, tenant_id: 42, unit_id: 10, unit_label: 'A1', property_id: 1, property_name: 'Elim Springs',
  start_date: '2026-11-16', end_date: null, monthly_rent: '19000.00', deposit_amount: '19000.00', account_number: 'A1001',
  status: 'active', charges: [], balance: '0.00', deposit_held: '19000.00', agreement: null,
}
const tenant: TenantDetail = {
  id: 42, title: null, full_name: 'Steve Otieno', email: null, phone: null, id_number: null,
  emergency_name: null, emergency_phone: null, vehicles: [], has_portal_account: false, tenancies: [tenancy],
}
const charge = (id: number, description: string, amount: string, category: MoveOutCharge['category'] = 'damages'): MoveOutCharge => ({
  id, tenancy_id: 7, category, description, amount, invoice_id: null, created_at: '2026-11-20T10:00:00Z',
})

let charges: MoveOutCharge[]

beforeEach(() => {
  charges = [charge(1, 'Broken window', '3000.00'), charge(2, 'Cleaning', '500.00', 'other')]
  mocked.mockReset()
  mocked.mockImplementation(async (path: string, init?: { method?: string; json?: unknown }) => {
    if (path === '/tenancies/7/move-out-charges' && init?.method === 'POST') {
      const body = init.json as { category: MoveOutCharge['category']; description: string; amount: string }
      const added = charge(3, body.description, body.amount, body.category)
      charges = [...charges, added]
      return added
    }
    if (path === '/tenancies/7/move-out-charges') return charges
    if (path.startsWith('/move-out-charges/') && init?.method === 'DELETE') {
      charges = charges.filter((c) => `/move-out-charges/${c.id}` !== path)
      return undefined
    }
    if (path === '/tenancies/7/end') return { tenancy: { ...tenancy, status: 'ended' }, final_invoice_id: 3, final_invoice_number: 'INV1002KE', deposit_applied: '19000.00' }
    return []
  })
})

const show = (t: TenancyOut = tenancy) => renderPage(<TenancyTab tenant={{ ...tenant, tenancies: [t] }} tenancy={t} />)

describe('Move-out charges', () => {
  it('lists, adds and deletes pending charges with a total', async () => {
    const user = userEvent.setup()
    show()
    const section = (await screen.findByRole('heading', { name: 'Move-out charges' })).closest('section') ?? document.body
    expect(await within(section as HTMLElement).findByText('Broken window')).toBeInTheDocument()
    expect(within(section as HTMLElement).getByText('KSh 3,500.00')).toBeInTheDocument()

    await user.click(within(section as HTMLElement).getByRole('button', { name: 'Add move-out charge' }))
    const dialog = await screen.findByRole('dialog', { name: 'Add move-out charge' })
    await user.type(within(dialog).getByRole('textbox', { name: /description/i }), 'Repaint')
    await user.type(within(dialog).getByRole('textbox', { name: /amount/i }), '1200')
    await user.click(within(dialog).getByRole('button', { name: 'Add charge' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/tenancies/7/move-out-charges', {
        method: 'POST',
        json: { category: 'damages', description: 'Repaint', amount: '1200.00' },
      }),
    )
    expect(await within(section as HTMLElement).findByText('KSh 4,700.00')).toBeInTheDocument()

    await user.click(within(section as HTMLElement).getByRole('button', { name: 'Remove Cleaning' }))
    await user.click(await screen.findByRole('button', { name: 'Remove charge' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/move-out-charges/2', { method: 'DELETE' }))
    expect(await within(section as HTMLElement).findByText('KSh 4,200.00')).toBeInTheDocument()
  })

  it('validates the add form', async () => {
    const user = userEvent.setup()
    show()
    await user.click(await screen.findByRole('button', { name: 'Add move-out charge' }))
    const dialog = await screen.findByRole('dialog', { name: 'Add move-out charge' })
    await user.type(within(dialog).getByRole('textbox', { name: /amount/i }), '0')
    await user.click(within(dialog).getByRole('button', { name: 'Add charge' }))
    expect(await within(dialog).findByText('Describe the charge')).toBeInTheDocument()
    expect(within(dialog).getByText('Enter an amount greater than zero')).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/tenancies/7/move-out-charges', expect.objectContaining({ method: 'POST' }))
  })

  it('deducts from the deposit by default and shows the expected refund', async () => {
    const user = userEvent.setup()
    show()
    await screen.findByText('Broken window')
    await user.click(screen.getByRole('button', { name: /end tenancy/i }))
    const dialog = await screen.findByRole('dialog', { name: 'End tenancy' })
    expect(within(dialog).getByRole('radio', { name: 'Deduct from the deposit' })).toBeChecked()
    const summary = within(dialog).getByRole('group', { name: 'Settlement summary' })
    expect(within(summary).getByText('Move-out charges').nextSibling).toHaveTextContent('KSh 3,500.00')
    expect(within(summary).getByText('Deposit held').nextSibling).toHaveTextContent('KSh 19,000.00')
    expect(within(summary).getByText('Refund due').nextSibling).toHaveTextContent('KSh 15,500.00')
    await user.click(within(dialog).getByRole('button', { name: 'End tenancy now' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/tenancies/7/end', { method: 'POST', json: { end_date: todayISO(), apply_deposit: true } }),
    )
  })

  it('lets the tenant pay the charges and keeps the deposit held', async () => {
    const user = userEvent.setup()
    show()
    await screen.findByText('Broken window')
    await user.click(screen.getByRole('button', { name: /end tenancy/i }))
    const dialog = await screen.findByRole('dialog', { name: 'End tenancy' })
    await user.click(within(dialog).getByText('Tenant pays the charges'))
    const summary = within(dialog).getByRole('group', { name: 'Settlement summary' })
    expect(within(summary).getByText('Tenant owes').nextSibling).toHaveTextContent('KSh 3,500.00')
    expect(within(dialog).getByText(/use Apply deposit and then Refund/i)).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'End tenancy now' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/tenancies/7/end', { method: 'POST', json: { end_date: todayISO(), apply_deposit: false } }),
    )
  })

  it('shows no settlement figures while the charges load', async () => {
    const user = userEvent.setup()
    const base = mocked.getMockImplementation()!
    mocked.mockImplementation((path: string, init?: { method?: string; json?: unknown }) =>
      path === '/tenancies/7/move-out-charges' && !init?.method ? new Promise<MoveOutCharge[]>(() => {}) : base(path, init as never),
    )
    show()
    await user.click(await screen.findByRole('button', { name: /end tenancy/i }))
    const dialog = await screen.findByRole('dialog', { name: 'End tenancy' })
    expect(within(dialog).getByText('Loading move-out charges…')).toBeInTheDocument()
    expect(within(dialog).queryByRole('group', { name: 'Settlement summary' })).not.toBeInTheDocument()
    expect(within(dialog).queryByText(/Refund due|Tenant owes|Settled/)).not.toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'End tenancy now' })).toBeEnabled()
  })

  it('shows an error, not a result line, when the charges fail to load', async () => {
    const user = userEvent.setup()
    const base = mocked.getMockImplementation()!
    mocked.mockImplementation(async (path: string, init?: { method?: string; json?: unknown }) => {
      if (path === '/tenancies/7/move-out-charges' && !init?.method) throw new Error('boom')
      return base(path, init as never)
    })
    show()
    await user.click(await screen.findByRole('button', { name: /end tenancy/i }))
    const dialog = await screen.findByRole('dialog', { name: 'End tenancy' })
    expect(await within(dialog).findByText('Could not load the move-out charges.')).toBeInTheDocument()
    expect(within(dialog).queryByText(/Refund due|Tenant owes|Settled/)).not.toBeInTheDocument()
    expect(within(dialog).queryByText('Move-out charges')).not.toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'End tenancy now' })).toBeEnabled()
  })

  it('edits a charge with PATCH', async () => {
    const user = userEvent.setup()
    const base = mocked.getMockImplementation()!
    mocked.mockImplementation(async (path: string, init?: { method?: string; json?: unknown }) => {
      if (path === '/move-out-charges/1' && init?.method === 'PATCH') {
        const body = init.json as { description: string; amount: string }
        charges = charges.map((c) => (c.id === 1 ? { ...c, ...body } : c))
        return charges[0]
      }
      return base(path, init as never)
    })
    show()
    await user.click(await screen.findByRole('button', { name: 'Edit Broken window' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit move-out charge' })
    const amount = within(dialog).getByRole('textbox', { name: /amount/i })
    await user.clear(amount)
    await user.type(amount, '3200')
    await user.click(within(dialog).getByRole('button', { name: 'Save charge' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/move-out-charges/1', {
        method: 'PATCH',
        json: { category: 'damages', description: 'Broken window', amount: '3200.00' },
      }),
    )
    expect(await screen.findByText('KSh 3,700.00')).toBeInTheDocument()
  })

  it('hides the section on an ended tenancy', async () => {
    show({ ...tenancy, status: 'ended', end_date: '2026-11-30' })
    expect(await screen.findByText('A1 · Elim Springs')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Move-out charges' })).not.toBeInTheDocument()
  })
})
