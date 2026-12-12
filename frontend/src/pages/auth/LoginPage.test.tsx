import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { AuthProvider } from '../../auth/AuthProvider'
import { LoginPage } from './LoginPage'

vi.mock('../../api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../api/client')>()
  return {
    ...actual,
    api: vi.fn().mockRejectedValue({ status: 401, code: 'invalid_credentials' }),
  }
})

function renderPage() {
  return render(
    <MantineProvider>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <AuthProvider>
            <LoginPage />
          </AuthProvider>
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  )
}

describe('LoginPage', () => {
  beforeEach(() => {
    vi.mocked(api).mockReset().mockRejectedValue({ status: 401, code: 'invalid_credentials' })
  })

  it('shows friendly error on invalid credentials', async () => {
    renderPage()
    await userEvent.type(await screen.findByLabelText(/email/i), 'a@b.co')
    await userEvent.type(screen.getByLabelText(/^password$/i), 'wrongpass1')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('Email or password is incorrect.')).toBeInTheDocument()
  })

  it('hides the demo link when the server lists no demo accounts', async () => {
    vi.mocked(api).mockImplementation(async (path: string) => {
      if (path === '/auth/demo-accounts') return []
      throw { status: 401, code: 'invalid_credentials' }
    })
    renderPage()
    await screen.findByLabelText(/email/i)
    expect(screen.queryByRole('button', { name: /demo account/i })).not.toBeInTheDocument()
  })

  it('fills the form from the demo accounts modal without signing in', async () => {
    vi.mocked(api).mockImplementation(async (path: string) => {
      if (path === '/auth/demo-accounts')
        return [{ key: 'company_admin', label: 'Company admin', email: 'admin@kilima.test', password: 'demo-pass-1' }]
      throw { status: 401, code: 'invalid_credentials' }
    })
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Use a demo account' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Use Company admin demo account' }))
    expect(screen.getByLabelText(/email/i)).toHaveValue('admin@kilima.test')
    expect(screen.getByLabelText(/^password$/i)).toHaveValue('demo-pass-1')
    expect(api).not.toHaveBeenCalledWith('/auth/login', expect.anything())
  })
})
