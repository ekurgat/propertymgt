import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { MeOut } from '../api/types'
import { makeMe } from '../test/render'
import { AuthProvider } from './AuthProvider'
import { RequireAuth } from './RequireAuth'

const json = (status: number, body: unknown) =>
  Promise.resolve(new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }))

function Data() {
  const q = useQuery({ queryKey: ['data'], queryFn: () => api('/properties'), retry: false })
  return <div>{q.isError ? 'data error' : 'data page'}</div>
}

function renderApp() {
  render(
    <MantineProvider>
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/app']}>
          <AuthProvider>
            <Routes>
              <Route element={<RequireAuth />}>
                <Route path="/app" element={<Data />} />
              </Route>
              <Route path="/login" element={<div>login page</div>} />
              <Route path="/suspended" element={<div>suspended page</div>} />
            </Routes>
          </AuthProvider>
        </MemoryRouter>
      </QueryClientProvider>
    </MantineProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('session end handling', () => {
  it('refresh failure on a data call lands on /login', async () => {
    vi.stubGlobal('fetch', (url: string) => {
      if (url === '/api/auth/me') return json(200, makeMe())
      if (url === '/api/auth/refresh') return json(401, { detail: 'invalid_token' })
      return json(401, { detail: 'not_authenticated' })
    })
    renderApp()
    expect(await screen.findByText('login page')).toBeInTheDocument()
  })

  it('403 company_suspended on a data call lands on /suspended', async () => {
    let suspended = false
    vi.stubGlobal('fetch', (url: string) => {
      if (url === '/api/auth/me') {
        const m: MeOut = makeMe()
        if (suspended) m.companies[0].status = 'suspended'
        return json(200, m)
      }
      suspended = true
      return json(403, { detail: 'company_suspended' })
    })
    renderApp()
    await waitFor(() => expect(screen.getByText('suspended page')).toBeInTheDocument())
  })
})
