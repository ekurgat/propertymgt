import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { MeOut, MembershipRole, PortalOverview } from '../api/types'
import { makeMe, renderPage } from '../test/render'
import { BackOfficeShell } from './BackOfficeShell'
import { PortalShell } from './PortalShell'

let current: MeOut
const switchCompany = vi.fn()
// jsdom has no layout, so floating-ui reports the menu's anchor as detached and Mantine hides the
// open dropdown (hideDetached) a tick later: menu items are queried with `hidden: true`.
vi.mock('../auth/AuthProvider', () => ({ useAuth: () => ({ me: current, logout: vi.fn(), switchCompany }) }))
vi.mock('../api/client', async (orig) => ({ ...(await orig<typeof import('../api/client')>()), api: vi.fn() }))
let phone = false
vi.mock('../ui/useIsPhone', () => ({ useIsPhone: () => phone }))

const mocked = vi.mocked(api)
let hasLogo = false

function withRoles(...roles: MembershipRole[]): MeOut {
  const m = makeMe(roles[0])
  m.companies = [{ ...m.companies[0], roles }]
  return m
}

function Where() {
  return <output aria-label="location">{useLocation().pathname}</output>
}

const renderShell = (shell: 'back' | 'portal', path: string) =>
  renderPage(
    <>
      <Routes>
        <Route element={shell === 'back' ? <BackOfficeShell /> : <PortalShell />}>
          <Route path="*" element={<div>page</div>} />
        </Route>
      </Routes>
      <Where />
    </>,
    path,
  )

const location = () => screen.getByRole('status', { name: 'location' })

/** A user in company 5 (`roles`) and company 6 (`otherRoles`), active in 5. */
function twoCompanies(roles: MembershipRole[], otherRoles: MembershipRole[]): MeOut {
  const m = withRoles(...roles)
  m.companies.push({ id: 6, name: 'Other Co', role: otherRoles[0], roles: otherRoles, status: 'active' })
  return m
}

/** What switch-company returns: the same user, now active in company 6. */
const switchedTo6 = (m: MeOut): MeOut => ({ ...m, active_company_id: 6 })

beforeEach(() => {
  switchCompany.mockReset()
  phone = false
  hasLogo = false
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/portal/overview') return { company: { name: 'Co', has_logo: hasLogo } } as PortalOverview
    throw new Error(`unexpected ${path}`)
  })
})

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
    current = twoCompanies(['company_admin', 'tenant'], ['tenant'])
    switchCompany.mockResolvedValue(switchedTo6(current))
    renderShell('portal', '/portal')
    fireEvent.click(screen.getByRole('button', { name: 'Account menu' }))
    expect(await screen.findByRole('menuitem', { name: 'Back office', hidden: true })).toHaveAttribute('href', '/dashboard')
    fireEvent.click(screen.getByRole('menuitem', { name: 'Other Co', hidden: true }))
    expect(switchCompany).toHaveBeenCalledWith(6)
  })

  it('switching to a company where the user is only a tenant lands on /portal', async () => {
    current = twoCompanies(['company_admin', 'tenant'], ['tenant'])
    switchCompany.mockResolvedValue(switchedTo6(current))
    renderShell('portal', '/portal/water')
    fireEvent.click(screen.getByRole('button', { name: 'Account menu' }))
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Other Co', hidden: true }))
    await waitFor(() => expect(location()).toHaveTextContent(/^\/portal$/))
  })

  it('switching to a company where the user is staff lands on /dashboard', async () => {
    current = twoCompanies(['tenant'], ['company_staff'])
    switchCompany.mockResolvedValue(switchedTo6(current))
    renderShell('portal', '/portal/invoices')
    fireEvent.click(screen.getByRole('button', { name: 'Account menu' }))
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Other Co', hidden: true }))
    await waitFor(() => expect(location()).toHaveTextContent('/dashboard'))
    expect(switchCompany).toHaveBeenCalledWith(6)
  })

  it('a platform admin gets a "Platform" link', async () => {
    current = makeMe('tenant', true)
    renderShell('portal', '/portal')
    fireEvent.click(screen.getByRole('button', { name: 'Account menu' }))
    expect(await screen.findByRole('menuitem', { name: 'Platform', hidden: true })).toHaveAttribute('href', '/platform/companies')
  })

  it('shows the company logo when the company has one, else the name', async () => {
    current = withRoles('tenant')
    hasLogo = true
    renderShell('portal', '/portal')
    const logo = await screen.findByRole('img', { name: 'Co' })
    expect(logo).toHaveAttribute('src', '/api/portal/company/logo')
    expect(mocked).toHaveBeenCalledWith('/portal/overview')
  })

  it('on phones the nav is a tab bar at the foot, with the current tab marked', () => {
    phone = true
    current = withRoles('tenant')
    renderShell('portal', '/portal/payments')
    const navs = screen.getAllByRole('navigation', { name: 'Portal' })
    expect(navs).toHaveLength(1)
    const tabbar = navs[0]
    expect(tabbar).toHaveClass('tenms-tabbar-nav')
    expect(tabbar.closest('footer')).not.toBeNull()
    expect(within(tabbar).getByRole('link', { name: 'Payments' })).toHaveAttribute('aria-current', 'page')
    expect(within(tabbar).getByRole('link', { name: 'Overview' })).not.toHaveAttribute('aria-current')
  })
})

describe('BackOfficeShell company switch', () => {
  it('switching to a tenant-only company lands on /portal', async () => {
    current = twoCompanies(['company_admin'], ['tenant'])
    switchCompany.mockResolvedValue(switchedTo6(current))
    renderShell('back', '/dashboard')
    fireEvent.click(screen.getByRole('combobox', { name: 'Company' }))
    fireEvent.click(await screen.findByRole('option', { name: 'Other Co', hidden: true }))
    await waitFor(() => expect(location()).toHaveTextContent('/portal'))
    expect(switchCompany).toHaveBeenCalledWith(6)
  })
})
