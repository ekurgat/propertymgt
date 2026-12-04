import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { AuthProvider } from '../../auth/AuthProvider'
import { LoginPage } from './LoginPage'

vi.mock('../../api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../api/client')>()
  return {
    ...actual,
    api: vi.fn().mockRejectedValue({ status: 401, code: 'invalid_credentials' }),
  }
})

describe('LoginPage', () => {
  it('shows friendly error on invalid credentials', async () => {
    render(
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
    await userEvent.type(await screen.findByLabelText(/email/i), 'a@b.co')
    await userEvent.type(screen.getByLabelText(/^password$/i), 'wrongpass1')
    await userEvent.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('Email or password is incorrect.')).toBeInTheDocument()
  })
})
