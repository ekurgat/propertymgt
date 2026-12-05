import { MantineProvider } from '@mantine/core'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import type { MeOut, MembershipRole } from '../api/types'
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

function withRoles(...roles: MembershipRole[]): MeOut {
  const m = me('active')
  m.companies = [{ ...m.companies[0], role: roles[0], roles }]
  return m
}

function renderAt(m: MeOut | null, path = '/app') {
  current = m
  render(
    <MantineProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<RequireAuth />}>
            <Route path="/app" element={<div>child</div>} />
            <Route path="/dashboard" element={<div>back office</div>} />
          </Route>
          <Route element={<RequireAuth area="portal" />}>
            <Route path="/portal" element={<div>portal page</div>} />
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
  it('tenant-only role -> /portal; staff routes are not reachable', () => {
    renderAt(withRoles('tenant'))
    expect(screen.getByText('portal page')).toBeInTheDocument()
  })
  it('staff + tenant stays in the back office', () => {
    renderAt(withRoles('company_staff', 'tenant'))
    expect(screen.getByText('child')).toBeInTheDocument()
  })
  it('staff + tenant may open the portal', () => {
    renderAt(withRoles('company_staff', 'tenant'), '/portal')
    expect(screen.getByText('portal page')).toBeInTheDocument()
  })
  it('portal without the tenant role -> /dashboard', () => {
    renderAt(withRoles('company_admin', 'company_staff'), '/portal')
    expect(screen.getByText('back office')).toBeInTheDocument()
  })
  it('portal: pending company -> /pending', () => {
    const m = withRoles('tenant')
    m.companies[0].status = 'pending'
    renderAt(m, '/portal')
    expect(screen.getByText('pending page')).toBeInTheDocument()
  })
  it('portal: suspended company -> suspended notice', () => {
    const m = withRoles('tenant')
    m.companies[0].status = 'suspended'
    renderAt(m, '/portal')
    expect(screen.getByText('suspended page')).toBeInTheDocument()
  })
  it('portal: platform admin without a company -> /platform/companies', () => {
    renderAt(me(null, true), '/portal')
    expect(screen.getByText('platform page')).toBeInTheDocument()
  })
  it('portal: no session -> /login', () => {
    renderAt(null, '/portal')
    expect(screen.getByText('login page')).toBeInTheDocument()
  })
})
