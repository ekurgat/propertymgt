import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import type { MeOut } from '../api/types'
import { makeMe } from '../test/render'
import { RequirePlatformAdmin } from './RequirePlatformAdmin'

let current: MeOut | null = null
vi.mock('./AuthProvider', () => ({ useAuth: () => ({ me: current, loading: false }) }))

function renderAt(m: MeOut | null) {
  current = m
  render(
    <MemoryRouter initialEntries={['/platform/companies']}>
      <Routes>
        <Route element={<RequirePlatformAdmin />}>
          <Route path="/platform/companies" element={<div>platform page</div>} />
        </Route>
        <Route path="/properties" element={<div>properties page</div>} />
        <Route path="/login" element={<div>login page</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('RequirePlatformAdmin', () => {
  it('allows platform admins', () => {
    renderAt(makeMe('company_admin', true))
    expect(screen.getByText('platform page')).toBeInTheDocument()
  })
  it('redirects non-admins to /properties', () => {
    renderAt(makeMe())
    expect(screen.getByText('properties page')).toBeInTheDocument()
  })
  it('redirects anonymous to /login', () => {
    renderAt(null)
    expect(screen.getByText('login page')).toBeInTheDocument()
  })
})
