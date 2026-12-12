import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api } from '../../api/client'
import type { MembershipRole, MpesaCallback, MpesaConfig } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { MpesaSettingsPage } from './MpesaSettingsPage'

vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
let role: MembershipRole = 'company_admin'
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: makeMe(role) }) }))

const mocked = vi.mocked(api)
const empty: MpesaConfig = {
  configured: false, shortcode: null, environment: 'sandbox', consumer_key_set: false, consumer_secret_set: false,
  confirmation_url: null, validation_url: null, registered_at: null,
}
const saved: MpesaConfig = {
  configured: true, shortcode: '600999', environment: 'sandbox', consumer_key_set: true, consumer_secret_set: true,
  confirmation_url: 'https://tenms.test/api/daraja/abc/confirmation', validation_url: 'https://tenms.test/api/daraja/abc/validation',
  registered_at: null,
}
const callbacks: MpesaCallback[] = [
  { id: 2, received_at: '2026-10-02T20:30:00Z', processed_at: null, trans_id: 'TKL2', amount: '50', account: 'X', payer_phone: null, status: 'failed', error: 'invalid_trans_time', payment_id: null, payment_status: null },
  { id: 1, received_at: '2026-10-02T20:00:00Z', processed_at: '2026-10-02T20:00:01Z', trans_id: 'TKL1', amount: '5000.00', account: 'A1001', payer_phone: '2547', status: 'recorded', error: null, payment_id: 9, payment_status: 'matched' },
]

function serve(config: MpesaConfig) {
  mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
    if (path === '/company/mpesa' && !init?.method) return config
    if (path === '/company/mpesa' && init?.method === 'PUT') return saved
    if (path === '/company/mpesa/callbacks') return callbacks
    return undefined
  })
}

beforeEach(() => {
  mocked.mockReset()
  role = 'company_admin'
})

describe('MpesaSettingsPage', () => {
  it('first save sends the shortcode, environment, key and secret', async () => {
    serve(empty)
    const user = userEvent.setup()
    renderPage(<MpesaSettingsPage />)
    const shortcode = await screen.findByLabelText(/shortcode/i)
    await user.click(screen.getByRole('button', { name: /save/i }))
    expect(await screen.findByText(/enter the consumer key/i)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/company/mpesa', expect.objectContaining({ method: 'PUT' }))

    await user.type(shortcode, ' 600999 ')
    await user.click(screen.getByText('Production'))
    await user.type(screen.getByLabelText(/consumer key/i), 'key1')
    await user.type(screen.getByLabelText(/consumer secret/i), 'secret1')
    await user.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/company/mpesa', {
        method: 'PUT',
        json: { shortcode: '600999', environment: 'production', consumer_key: 'key1', consumer_secret: 'secret1' },
      }),
    )
  })

  it('does not prefill saved secrets and omits blank ones on save', async () => {
    serve(saved)
    const user = userEvent.setup()
    renderPage(<MpesaSettingsPage />)
    expect(await screen.findByLabelText(/shortcode/i)).toHaveValue('600999')
    const key = screen.getByLabelText(/consumer key/i)
    const secret = screen.getByLabelText(/consumer secret/i)
    expect(key).toHaveValue('')
    expect(secret).toHaveValue('')
    expect(key).toHaveAttribute('placeholder', expect.stringMatching(/saved/i))
    expect(secret).toHaveAttribute('placeholder', expect.stringMatching(/saved/i))
    expect(screen.getByRole('textbox', { name: /^confirmation url/i })).toHaveValue(saved.confirmation_url)
    expect(screen.getByText(/not registered yet/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /save/i }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/company/mpesa', { method: 'PUT', json: { shortcode: '600999', environment: 'sandbox' } }),
    )
    // recent callbacks, with the reason a failed one made no payment
    expect(await screen.findByText('TKL1')).toBeInTheDocument()
    expect(screen.getByText(/transaction time is not valid/i)).toBeInTheDocument()
  })

  it('shows what Safaricom said when registration fails', async () => {
    serve(saved)
    const base = mocked.getMockImplementation()!
    mocked.mockImplementation(async (path: string, init?: { method?: string }) => {
      if (path === '/company/mpesa/register') throw new ApiError(502, 'mpesa_register_failed', { message: 'Duplicate notification info' })
      return base(path, init)
    })
    const user = userEvent.setup()
    renderPage(<MpesaSettingsPage />)
    await user.click(await screen.findByRole('button', { name: /register urls/i }))
    expect(await screen.findByText(/refused to register the URLs. Safaricom said: Duplicate notification info/)).toBeInTheDocument()
  })

  it('issues new callback URLs only after confirming that the old ones stop working', async () => {
    serve(saved)
    const base = mocked.getMockImplementation()!
    const rotated = { ...saved, confirmation_url: 'https://tenms.test/api/daraja/new/confirmation', validation_url: 'https://tenms.test/api/daraja/new/validation' }
    mocked.mockImplementation(async (path: string, init?: { method?: string }) => (path === '/company/mpesa/rotate-token' ? rotated : base(path, init)))
    const user = userEvent.setup()
    renderPage(<MpesaSettingsPage />)
    await user.click(await screen.findByRole('button', { name: /new urls/i }))
    expect(await screen.findByText(/stop working immediately/i)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/company/mpesa/rotate-token', expect.anything())
    await user.click(screen.getByRole('button', { name: /issue new urls/i }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/company/mpesa/rotate-token', { method: 'POST' }))
    await waitFor(() => expect(screen.getByRole('textbox', { name: /^confirmation url/i })).toHaveValue(rotated.confirmation_url))
  })

  it('is for those whose role includes the M-Pesa settings', async () => {
    role = 'company_staff'
    mocked.mockImplementation(async (path: string) => (path === '/roles/mine' ? { permissions: ['payments.view'] } : undefined))
    renderPage(<MpesaSettingsPage />)
    expect(await screen.findByText(/does not include the M-Pesa connection/i)).toBeInTheDocument()
    expect(mocked.mock.calls.map((c) => c[0])).toEqual(['/roles/mine'])
  })
})
