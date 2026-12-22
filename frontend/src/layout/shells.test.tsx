import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import type { BillingRunSummary, Dashboard, MeOut, MembershipRole, MpesaConfig, PortalOverview, SearchResponse } from '../api/types'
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
let runs: BillingRunSummary[] = []
let unmatchedCount = 0
let openMaintenance = 0
let mpesaConfigured = false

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
  m.companies.push({ id: 6, name: 'Other Co', role: otherRoles[0], roles: otherRoles, status: 'active', hr_enabled: false })
  return m
}

/** What switch-company returns: the same user, now active in company 6. */
const switchedTo6 = (m: MeOut): MeOut => ({ ...m, active_company_id: 6 })

let staffPermissions = ['dashboard.view', 'properties.manage', 'tenants.view', 'readings.view', 'billing.view', 'payments.view', 'maintenance.view', 'reports.view']
let myEmployee: { id: number; number: string; full_name: string } | null = null

beforeEach(() => {
  switchCompany.mockReset()
  myEmployee = null
  staffPermissions = ['dashboard.view', 'properties.manage', 'tenants.view', 'readings.view', 'billing.view', 'payments.view', 'maintenance.view', 'reports.view']
  phone = false
  hasLogo = false
  runs = []
  unmatchedCount = 0
  openMaintenance = 0
  mpesaConfigured = false
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/portal/overview') return { company: { name: 'Co', has_logo: hasLogo } } as PortalOverview
    if (path === '/portal/maintenance') return []
    if (path === '/billing-runs') return runs
    if (path === '/my/employee') return myEmployee
    if (path === '/roles/mine') return { permissions: staffPermissions }
    if (path === '/dashboard?months=6') return { unmatched_payments: { count: unmatchedCount, amount: '0.00' }, open_maintenance: openMaintenance } as Dashboard
    if (path === '/company/mpesa') return { configured: mpesaConfigured, shortcode: mpesaConfigured ? '600100' : null } as MpesaConfig
    if (path === '/search?q=mary') {
      return { results: [{ kind: 'tenant', id: 7, title: 'Mary Wanjiru', subtitle: 'A1001 · Elim Springs B2', url: '/tenants/7' }] } as SearchResponse
    }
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
  it('shows a small number on Requests when the office has updated something', async () => {
    current = withRoles('tenant')
    mocked.mockImplementation(async (path: string) => (path === '/portal/maintenance' ? [{ id: 1, unseen_update: true }, { id: 2, unseen_update: true }, { id: 3, unseen_update: false }] : undefined) as never)
    renderShell('portal', '/portal')
    const nav = screen.getByRole('navigation', { name: 'Portal' })
    expect(await within(nav).findByRole('link', { name: /^Requests\s*, 2 with an update from the office$/ })).toHaveTextContent('Requests2')
  })

  it('shows the company, the four destinations with the current one marked, and no back-office link for a tenant', async () => {
    current = withRoles('tenant')
    renderShell('portal', '/portal/invoices')
    expect(screen.getByRole('link', { name: 'Co' })).toHaveAttribute('href', '/portal')
    const nav = screen.getByRole('navigation', { name: 'Portal' })
    expect(within(nav).getAllByRole('link').map((a) => a.textContent)).toEqual(['Overview', 'Invoices', 'Payments', 'Water', 'Requests'])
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
    expect(await screen.findByRole('menuitem', { name: 'Platform', hidden: true })).toHaveAttribute('href', '/platform')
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
    fireEvent.click(screen.getByRole('button', { name: /Switch company/ }))
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Other Co', hidden: true }))
    await waitFor(() => expect(location()).toHaveTextContent('/portal'))
    expect(switchCompany).toHaveBeenCalledWith(6)
  })
})

describe('BackOfficeShell rail', () => {
  it('a single company shows its name under the wordmark and no switcher', () => {
    current = withRoles('company_staff')
    renderShell('back', '/dashboard')
    expect(screen.getByText('Co')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Switch company/ })).not.toBeInTheDocument()
  })

  it('shows the HR & Payroll group only when the company has the module on', () => {
    current = makeMe('company_admin', false, false)
    const off = renderShell('back', '/dashboard')
    expect(screen.queryByRole('region', { name: 'HR & Payroll' })).not.toBeInTheDocument()
    off.unmount()
    current = makeMe('company_admin', false, true)
    renderShell('back', '/dashboard')
    const group = screen.getByRole('region', { name: 'HR & Payroll' })
    expect(within(group).getByRole('link', { name: 'Employees' })).toHaveAttribute('href', '/hr/employees')
    expect(within(group).getByRole('link', { name: 'Payroll' })).toHaveAttribute('href', '/payroll')
  })

  it('HR & Payroll links follow the role permissions', async () => {
    current = makeMe('company_staff', false, true) // /roles/mine grants no hr.* keys
    renderShell('back', '/dashboard')
    await screen.findByRole('link', { name: 'Tenants' })
    expect(screen.queryByRole('link', { name: 'Employees' })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'HR & Payroll' })).not.toBeInTheDocument()
  })

  it('a user linked to an employee gets My payslips, even without HR permissions', async () => {
    current = makeMe('company_staff', false, true) // /roles/mine grants no hr.* keys
    myEmployee = { id: 7, number: 'EMP0007', full_name: 'Jane Wambui' }
    renderShell('back', '/dashboard')
    const link = await screen.findByRole('link', { name: 'My payslips' })
    expect(link).toHaveAttribute('href', '/hr/my-payslips')
    expect(screen.queryByRole('link', { name: 'Employees' })).not.toBeInTheDocument()
  })

  it('no My payslips for an unlinked user', async () => {
    current = makeMe('company_admin', false, true)
    renderShell('back', '/dashboard')
    await screen.findByRole('link', { name: 'Employees' })
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/my/employee'))
    expect(screen.queryByRole('link', { name: 'My payslips' })).not.toBeInTheDocument()
  })

  it('badges Billing when a draft run is waiting and Payments with the unmatched count', async () => {
    current = withRoles('company_staff')
    runs = [{ id: 9, period: '2026-12-01', status: 'draft', created_at: '', issued_at: null, invoice_count: 1, charges: '1.00' }]
    unmatchedCount = 3
    renderShell('back', '/billing')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    const billing = await within(nav).findByRole('link', { name: /^Billing.*draft run is waiting/ })
    expect(billing).toHaveTextContent('Draft')
    expect(billing).toHaveAttribute('aria-current', 'page')
    expect(await within(nav).findByRole('link', { name: /^Payments.*3 unmatched/ })).toHaveAttribute('href', '/payments')
  })

  it('badges Maintenance with the open request count', async () => {
    current = withRoles('company_staff')
    openMaintenance = 4
    renderShell('back', '/dashboard')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    const link = await within(nav).findByRole('link', { name: /^Maintenance.*4 open/ })
    expect(link).toHaveAttribute('href', '/maintenance')
    expect(link).toHaveTextContent('4')
  })

  it('no badges when nothing is waiting', async () => {
    current = withRoles('company_staff')
    renderShell('back', '/dashboard')
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/dashboard?months=6'))
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(within(nav).getByRole('link', { name: 'Billing' })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: 'Payments' })).toBeInTheDocument()
    expect(within(nav).getByRole('link', { name: 'Maintenance' })).toBeInTheDocument()
  })

  it('shows Maintenance to a user who holds only expenses.view', async () => {
    current = withRoles('company_staff')
    staffPermissions = ['properties.manage', 'expenses.view']
    renderShell('back', '/properties')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(await within(nav).findByRole('link', { name: 'Maintenance' })).toHaveAttribute('href', '/maintenance')
  })

  it('hides Maintenance from a user with neither maintenance.view nor expenses.view', async () => {
    current = withRoles('company_staff')
    staffPermissions = ['properties.manage']
    renderShell('back', '/properties')
    const nav = screen.getByRole('navigation', { name: 'Main' })
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/roles/mine'))
    await within(nav).findByRole('link', { name: 'Properties' })
    expect(within(nav).queryByRole('link', { name: 'Maintenance' })).not.toBeInTheDocument()
  })

  it('admins see the M-Pesa status: a set-up link when not connected', async () => {
    current = withRoles('company_admin')
    renderShell('back', '/dashboard')
    expect(await screen.findByRole('link', { name: /Not connected/ })).toHaveAttribute('href', '/settings/mpesa')
  })

  it('admins see "Connected" when Daraja is configured; staff never ask', async () => {
    current = withRoles('company_admin')
    mpesaConfigured = true
    renderShell('back', '/dashboard')
    expect(await screen.findByText('Connected')).toBeInTheDocument()
    expect(screen.getByText(/Paybill 600100/)).toBeInTheDocument()
  })

  it('staff do not query the admin-only M-Pesa settings', async () => {
    current = withRoles('company_staff')
    renderShell('back', '/dashboard')
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/billing-runs'))
    expect(mocked).not.toHaveBeenCalledWith('/company/mpesa')
    expect(screen.queryByText(/M-Pesa Paybill/)).not.toBeInTheDocument()
  })

  it('the top bar shows Nairobi time and the user pill with initials', () => {
    current = withRoles('company_staff')
    renderShell('back', '/dashboard')
    expect(screen.getByText('Nairobi · EAT')).toBeInTheDocument()
    expect(within(screen.getByRole('button', { name: 'User menu' })).getByText('A')).toBeInTheDocument()
  })
})

describe('Quick search', () => {
  it('opens from the top bar, lists pages the user can open, and finds records through /api/search', async () => {
    current = withRoles('company_staff')
    renderShell('back', '/dashboard')
    fireEvent.click(screen.getAllByRole('button', { name: 'Quick search' })[0])
    const input = await screen.findByRole('textbox', { name: 'Quick search' })
    // staff: no admin-only settings among the destinations
    expect(screen.getByRole('button', { name: 'Payments' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'M-Pesa' })).not.toBeInTheDocument()
    fireEvent.change(input, { target: { value: 'mary' } })
    const hit = await screen.findByRole('button', { name: /Mary Wanjiru/ }, { timeout: 2000 })
    expect(mocked).toHaveBeenCalledWith('/search?q=mary')
    fireEvent.click(hit)
    await waitFor(() => expect(location()).toHaveTextContent('/tenants/7'))
  })

  it('does not search below two characters', async () => {
    current = withRoles('company_staff')
    renderShell('back', '/dashboard')
    fireEvent.click(screen.getAllByRole('button', { name: 'Quick search' })[0])
    const input = await screen.findByRole('textbox', { name: 'Quick search' })
    fireEvent.change(input, { target: { value: 'm' } })
    await new Promise((r) => setTimeout(r, 300))
    expect(mocked.mock.calls.some(([p]) => String(p).startsWith('/search'))).toBe(false)
  })
})
