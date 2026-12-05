import { fireEvent, screen, within } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { MeOut, MembershipRole } from '../api/types'
import { makeMe, renderPage } from '../test/render'
import { BackOfficeShell } from './BackOfficeShell'
import { PortalShell } from './PortalShell'

let current: MeOut
const switchCompany = vi.fn()
// jsdom has no layout, so floating-ui reports the menu's anchor as detached and Mantine hides the
// open dropdown (hideDetached) a tick later: menu items are queried with `hidden: true`.
vi.mock('../auth/AuthProvider', () => ({ useAuth: () => ({ me: current, logout: vi.fn(), switchCompany }) }))

function withRoles(...roles: MembershipRole[]): MeOut {
  const m = makeMe(roles[0])
  m.companies = [{ ...m.companies[0], roles }]
  return m
}

const renderShell = (shell: 'back' | 'portal', path: string) =>
  renderPage(
    <Routes>
      <Route element={shell === 'back' ? <BackOfficeShell /> : <PortalShell />}>
        <Route path="*" element={<div>page</div>} />
      </Route>
    </Routes>,
    path,
  )

beforeEach(() => switchCompany.mockReset())

describe('BackOfficeShell user menu', () => {
  it('staff + tenant gets a "My tenancy" link to the portal', async () => {
    current = withRoles('company_staff', 'tenant')
    renderShell('back', '/dashboard')
    fireEvent.click(screen.getByRole('button', { name: 'User menu' }))
    expect(await screen.findByRole('menuitem', { name: 'My tenancy', hidden: true })).toHaveAttribute('href', '/portal')
  })
  it('staff only: no portal link', async () => {
    current = withRoles('company_staff')
    renderShell('back', '/dashboard')
    fireEvent.click(screen.getByRole('button', { name: 'User menu' }))
    await screen.findByRole('menuitem', { name: 'Log out', hidden: true })
    expect(screen.queryByRole('menuitem', { name: 'My tenancy', hidden: true })).not.toBeInTheDocument()
  })
})

describe('PortalShell', () => {
  it('shows the company, the four destinations with the current one marked, and no back-office link for a tenant', async () => {
    current = withRoles('tenant')
    renderShell('portal', '/portal/invoices')
    expect(screen.getByRole('link', { name: 'Co' })).toHaveAttribute('href', '/portal')
    const nav = screen.getByRole('navigation', { name: 'Portal' })
    expect(within(nav).getAllByRole('link').map((a) => a.textContent)).toEqual(['Overview', 'Invoices', 'Payments', 'Water'])
    expect(within(nav).getByRole('link', { name: 'Invoices' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByText('TenMS')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Account menu' }))
    await screen.findByRole('menuitem', { name: 'Log out', hidden: true })
    expect(screen.queryByRole('menuitem', { name: 'Back office', hidden: true })).not.toBeInTheDocument()
    expect(screen.queryByText('Switch company')).not.toBeInTheDocument()
  })
  it('staff + tenant gets "Back office"; several companies get a switcher', async () => {
    current = withRoles('company_admin', 'tenant')
    current.companies.push({ id: 6, name: 'Other Co', role: 'tenant', roles: ['tenant'], status: 'active' })
    switchCompany.mockResolvedValue(current)
    renderShell('portal', '/portal')
    fireEvent.click(screen.getByRole('button', { name: 'Account menu' }))
    expect(await screen.findByRole('menuitem', { name: 'Back office', hidden: true })).toHaveAttribute('href', '/dashboard')
    fireEvent.click(screen.getByRole('menuitem', { name: 'Other Co', hidden: true }))
    expect(switchCompany).toHaveBeenCalledWith(6)
  })
})
