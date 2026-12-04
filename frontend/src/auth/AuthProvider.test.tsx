import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { makeMe } from '../test/render'
import { AuthProvider, useAuth } from './AuthProvider'

vi.mock('../api/client', async (orig) => ({ ...(await orig<typeof import('../api/client')>()), api: vi.fn() }))
const mocked = vi.mocked(api)

function Buttons() {
  const { switchCompany, logout, login, me } = useAuth()
  if (!me) return <div>anon</div>
  return (
    <>
      <button onClick={() => void switchCompany(6)}>switch</button>
      <button onClick={() => void logout()}>logout</button>
      <button onClick={() => void login('a@b.co', 'x')}>login</button>
    </>
  )
}

function setup() {
  const client = new QueryClient()
  client.setQueryData(['properties', { archived: false }], [{ id: 1 }])
  mocked.mockImplementation(async (path: string) => (path === '/auth/me' || path === '/auth/switch-company' || path === '/auth/login' ? makeMe() : undefined))
  render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <Buttons />
      </AuthProvider>
    </QueryClientProvider>,
  )
  return client
}

describe('AuthProvider cache hygiene', () => {
  beforeEach(() => mocked.mockReset())

  it('switchCompany clears cached queries', async () => {
    const client = setup()
    await userEvent.click(await screen.findByText('switch'))
    await waitFor(() => expect(client.getQueryCache().getAll()).toHaveLength(0))
  })
  it('logout clears cached queries', async () => {
    const client = setup()
    await userEvent.click(await screen.findByText('logout'))
    await waitFor(() => expect(client.getQueryCache().getAll()).toHaveLength(0))
    expect(await screen.findByText('anon')).toBeInTheDocument()
  })
  it('login clears cached queries', async () => {
    const client = setup()
    await userEvent.click(await screen.findByText('login'))
    await waitFor(() => expect(client.getQueryCache().getAll()).toHaveLength(0))
  })
})
