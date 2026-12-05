import { MantineProvider } from '@mantine/core'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import type { MeOut } from '../api/types'
import { RequireAuth } from './RequireAuth'

let current: MeOut | null = null
vi.mock('./AuthProvider', () => ({
  useAuth: () => ({ me: current, loading: false }),
}))

function me(status: string | null, admin = false): MeOut {
  return {
    user: { id: 1, email: 'a@b.co', full_name: 'A', is_platform_admin: admin },
    companies: status ? [{ id: 5, name: 'Co', role: 'company_admin', roles: ['company_admin'], status }] : [],
    active_company_id: status ? 5 : null,
  }
}

function renderAt(m: MeOut | null) {
  current = m
  render(
    <MantineProvider>
      <MemoryRouter initialEntries={['/app']}>
        <Routes>
          <Route element={<RequireAuth />}>
            <Route path="/app" element={<div>child</div>} />
          </Route>
          <Route path="/login" element={<div>login page</div>} />
          <Route path="/pending" element={<div>pending page</div>} />
          <Route path="/no-access" element={<div>no access page</div>} />
          <Route path="/suspended" element={<div>suspended page</div>} />
          <Route path="/platform/companies" element={<div>platform page</div>} />
        </Routes>
      </MemoryRouter>
    </MantineProvider>,
  )
}

describe('RequireAuth', () => {
  it('no session -> /login', () => {
    renderAt(null)
    expect(screen.getByText('login page')).toBeInTheDocument()
  })
  it('pending -> /pending', () => {
    renderAt(me('pending'))
    expect(screen.getByText('pending page')).toBeInTheDocument()
  })
  it('suspended -> suspended notice', () => {
    renderAt(me('suspended'))
    expect(screen.getByText('suspended page')).toBeInTheDocument()
  })
  it('platform admin without company -> /platform/companies', () => {
    renderAt(me(null, true))
    expect(screen.getByText('platform page')).toBeInTheDocument()
  })
  it('non-admin without a company -> /no-access', () => {
    renderAt(me(null))
    expect(screen.getByText('no access page')).toBeInTheDocument()
  })
  it('active -> child', () => {
    renderAt(me('active'))
    expect(screen.getByText('child')).toBeInTheDocument()
  })
})
