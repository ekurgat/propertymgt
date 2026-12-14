import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, apiBlob } from '../../api/client'
import type { Inbox } from '../../api/types'
import { renderPage } from '../../test/render'
import { InboxPage } from './InboxPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn(), apiBlob: vi.fn() }))
const mocked = vi.mocked(api)
const blob = vi.mocked(apiBlob)

const DATA: Inbox = {
  unread: 1,
  invoices: [
    { id: 7, number: 'TMS00007', period: '2026-12-01', unit_count: 14, unit_rate: '400.00', subscription: '5600.00', onboarding_fee: '5000.00', total: '10600.00', status: 'sent', issued_on: '2026-12-10', due_on: '2026-12-17', paid_on: null, read: false, email_subject: 'TenMS invoice TMS00007 for December 2026', email_body: 'Hello Kilima Homes,\n\nTotal due: KSh 10,600.00' },
    { id: 3, number: 'TMS00003', period: '2026-11-01', unit_count: 14, unit_rate: '400.00', subscription: '5600.00', onboarding_fee: '0.00', total: '5600.00', status: 'paid', issued_on: '2026-11-10', due_on: '2026-11-17', paid_on: '2026-11-12', read: true, email_subject: 'TenMS invoice TMS00003 for November 2026', email_body: 'Hello Kilima Homes,\n\nTotal due: KSh 5,600.00' },
  ],
}

beforeEach(() => {
  mocked.mockReset()
  blob.mockReset()
  blob.mockResolvedValue({ blob: new Blob(['%PDF-1.4'], { type: 'application/pdf' }), filename: 'Invoice-TMS00007.pdf' })
  URL.createObjectURL = vi.fn(() => 'blob:invoice')
  URL.revokeObjectURL = vi.fn()
  mocked.mockImplementation(async (path: string) => (path === '/inbox' ? DATA : undefined) as never)
})

describe('InboxPage', () => {
  it('lists the invoices, and View invoice opens the PDF and marks an unread one read', async () => {
    const user = userEvent.setup()
    renderPage(<InboxPage />)
    expect(await screen.findByText('TMS00007')).toBeInTheDocument()
    expect(screen.getByText('Paid')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'View invoice TMS00007' }))
    expect(await screen.findByRole('dialog', { name: 'Invoice TMS00007' })).toBeInTheDocument()
    expect(blob).toHaveBeenCalledWith('/inbox/invoice?invoice_id=7')
    expect(mocked).toHaveBeenCalledWith('/inbox/read', { method: 'POST', json: { invoice_id: 7 } })
  })

  it('shows the email text, with the invoice PDF one click away', async () => {
    const user = userEvent.setup()
    renderPage(<InboxPage />)
    await user.click(await screen.findByRole('button', { name: 'View email for TMS00007' }))
    expect(await screen.findByText('TenMS invoice TMS00007 for December 2026')).toBeInTheDocument()
    expect(screen.getByText(/Total due: KSh 10,600.00/)).toBeInTheDocument()
    expect(mocked).toHaveBeenCalledWith('/inbox/read', { method: 'POST', json: { invoice_id: 7 } })
    await user.click(screen.getByRole('button', { name: 'Invoice-TMS00007.pdf' }))
    expect(await screen.findByRole('dialog', { name: 'Invoice TMS00007' })).toBeInTheDocument()
    expect(blob).toHaveBeenCalledWith('/inbox/invoice?invoice_id=7')
  })

  it('offers a receipt for a paid invoice only', async () => {
    const user = userEvent.setup()
    renderPage(<InboxPage />)
    await user.click(await screen.findByRole('button', { name: 'Receipt for TMS00003' }))
    expect(await screen.findByRole('dialog', { name: 'Receipt for TMS00003' })).toBeInTheDocument()
    expect(blob).toHaveBeenCalledWith('/inbox/receipt?invoice_id=3')
    expect(screen.queryByRole('button', { name: 'Receipt for TMS00007' })).not.toBeInTheDocument()
  })

  it('does not mark a read invoice again, and says when the inbox is empty', async () => {
    const user = userEvent.setup()
    const { unmount } = renderPage(<InboxPage />)
    await user.click(await screen.findByRole('button', { name: 'View invoice TMS00003' }))
    expect(await screen.findByRole('dialog', { name: 'Invoice TMS00003' })).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/inbox/read', expect.anything())
    unmount()
    mocked.mockResolvedValue({ unread: 0, invoices: [] })
    renderPage(<InboxPage />)
    expect(await screen.findByText('Nothing here yet')).toBeInTheDocument()
  })
})
