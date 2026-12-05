import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { PortalPayments } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { novPayment, portalPayment } from './fixtures'
import { PortalPaymentsPage } from './PortalPaymentsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe('tenant') }) }))

const mocked = vi.mocked(api)
let data: PortalPayments
beforeEach(() => {
  data = {
    total: '43400.00',
    count: 2,
    payments: [portalPayment(), novPayment],
  }
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/portal/payments') return data
    throw new Error(`unexpected ${path}`)
  })
})

const stat = (label: string) => screen.getByText(label, { selector: 'p' }).closest('.tenms-stat')!

describe('PortalPaymentsPage', () => {
  it('shows the total and count, lists payments, and searches them', async () => {
    const user = userEvent.setup()
    renderPage(<PortalPaymentsPage />, '/portal/payments')
    expect(await screen.findByText('SLK4ABC123')).toBeInTheDocument()
    expect(stat('Total paid')).toHaveTextContent('KSh 43,400.00')
    expect(stat('Payments')).toHaveTextContent('2')
    expect(stat('Payments')).toHaveTextContent('2 payments received')
    expect(screen.getByRole('link', { name: 'INV1004KE' })).toHaveAttribute('href', '/portal/invoices?invoice=29')
    expect(screen.getByText('November 2026')).toBeInTheDocument()
    await user.type(screen.getByRole('textbox', { name: 'Search payments' }), 'rkt9')
    expect(screen.queryByText('SLK4ABC123')).not.toBeInTheDocument()
    expect(screen.getByText('RKT9XYZ001')).toBeInTheDocument()
  })

  it('no payments yet: empty state', async () => {
    data = { total: '0.00', count: 0, payments: [] }
    renderPage(<PortalPaymentsPage />, '/portal/payments')
    expect(await screen.findByText('No payments yet')).toBeInTheDocument()
    expect(stat('Total paid')).toHaveTextContent('KSh 0.00')
  })
})
