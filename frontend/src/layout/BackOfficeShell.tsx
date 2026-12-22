import { ActionIcon, AppShell, Box, Burger, Group, Menu, NavLink, ScrollArea, Text, UnstyledButton, VisuallyHidden } from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import { spotlight } from '@mantine/spotlight'
import {
  IconBuildingCommunity,
  IconBuildingSkyscraper,
  IconChartPie,
  IconCash,
  IconCashBanknote,
  IconChartBar,
  IconCheck,
  IconChevronDown,
  IconDeviceMobileDollar,
  IconFileImport,
  IconFileInvoice,
  IconFileText,
  IconGauge,
  IconHome,
  IconInbox,
  IconLayoutDashboard,
  IconLogout,
  IconPercentage,
  IconReceipt2,
  IconSearch,
  IconSettings,
  IconShieldLock,
  IconTool,
  IconUserSquare,
  IconUsers,
  IconUsersGroup,
  type Icon,
} from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useEffect, type ReactNode } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { BillingRunSummary, CompanyMembership, Inbox, MeOut, MpesaConfig, PermissionKey } from '../api/types'
import { useAuth } from '../auth/AuthProvider'
import { hasTenantRole, homePath } from '../auth/home'
import { usePermissions } from '../auth/permissions'
import { DASHBOARD_MONTHS, dashboardQuery } from '../pages/dashboard/dashboard'
import { QuickSearch } from './QuickSearch'
import { quickSearchKeys } from './text'
import { Clock, ColorSchemeButton, UserPill } from './TopBar'
import { BrandLogo } from '../components/BrandLogo'
import { Copyright } from '../ui/Copyright'
import { myEmployeeQuery } from '../pages/hr/hrQueries'


interface NavItem {
  to: string
  label: string
  icon: Icon
  /** Shown only to those who hold this permission (company admins hold all). */
  perm?: PermissionKey | PermissionKey[]
  /** Shown only to company admins. */
  adminOnly?: boolean
}

const OPERATIONS: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: IconLayoutDashboard, perm: 'dashboard.view' },
  { to: '/properties', label: 'Properties', icon: IconBuildingCommunity },
  { to: '/tenants', label: 'Tenants', icon: IconUsers, perm: 'tenants.view' },
  { to: '/readings', label: 'Meter readings', icon: IconGauge, perm: 'readings.view' },
  { to: '/billing', label: 'Billing', icon: IconReceipt2, perm: 'billing.view' },
  { to: '/invoices', label: 'Invoices', icon: IconFileInvoice, perm: 'billing.view' },
  { to: '/payments', label: 'Payments', icon: IconCash, perm: 'payments.view' },
  { to: '/maintenance', label: 'Maintenance', icon: IconTool, perm: ['maintenance.view', 'expenses.view'] },
  { to: '/reports', label: 'Reports', icon: IconChartBar, perm: 'reports.view' },
]
/** Shown only in companies the platform has switched HR & Payroll on for. */
const HR: NavItem[] = [
  { to: '/hr/employees', label: 'Employees', icon: IconUserSquare, perm: 'hr.view' },
  { to: '/payroll', label: 'Payroll', icon: IconCashBanknote, perm: 'payroll.view' },
]
/** For a user whose login HR has linked to an employee record. */
const MY_PAYSLIPS: NavItem = { to: '/hr/my-payslips', label: 'My payslips', icon: IconFileText }
const SETTINGS: NavItem[] = [
  { to: '/inbox', label: 'Inbox', icon: IconInbox, adminOnly: true },
  { to: '/settings/company', label: 'Company', icon: IconSettings },
  { to: '/settings/staff', label: 'Users', icon: IconUsersGroup },
  { to: '/settings/roles', label: 'Roles & permissions', icon: IconShieldLock, perm: 'settings.roles' },
  { to: '/settings/mpesa', label: 'M-Pesa', icon: IconDeviceMobileDollar, perm: 'settings.mpesa' },
  { to: '/settings/import', label: 'Import', icon: IconFileImport, perm: 'settings.import' },
]
const PLATFORM: NavItem[] = [
  { to: '/platform', label: 'Platform overview', icon: IconChartPie },
  { to: '/platform/companies', label: 'Companies', icon: IconBuildingSkyscraper },
  { to: '/platform/billing', label: 'Billing', icon: IconReceipt2 },
  { to: '/platform/statutory', label: 'Statutory rates', icon: IconPercentage },
]

function RailGroup({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Box component="section" aria-label={label}>
      <Text className="tenms-rail-group">{label}</Text>
      {children}
    </Box>
  )
}

function NavBadge({ tone, children, srText }: { tone: 'draft' | 'count'; children: ReactNode; srText: string }) {
  return (
    <>
      <span className="tenms-nav-badge" data-tone={tone} aria-hidden>
        {children}
      </span>
      <VisuallyHidden>{srText}</VisuallyHidden>
    </>
  )
}

function CompanySwitcher({ me, active }: { me: MeOut; active: CompanyMembership | undefined }) {
  const { switchCompany } = useAuth()
  const navigate = useNavigate()
  if (me.companies.length <= 1) return null
  return (
    <Menu position="bottom-start" width="target" offset={6}>
      <Menu.Target>
        <UnstyledButton className="tenms-switcher" mt="sm" aria-label={`Company: ${active?.name ?? 'none'}. Switch company`}>
          <Box miw={0}>
            <Text className="tenms-switcher-label">Company</Text>
            <Text className="tenms-switcher-name" truncate>
              {active?.name ?? 'Choose a company'}
            </Text>
          </Box>
          <IconChevronDown size={16} stroke={1.75} aria-hidden />
        </UnstyledButton>
      </Menu.Target>
      <Menu.Dropdown>
        {me.companies.map((c) => (
          <Menu.Item
            key={c.id}
            rightSection={c.id === active?.id ? <IconCheck size={14} /> : null}
            aria-current={c.id === active?.id ? 'true' : undefined}
            onClick={() => c.id !== active?.id && void switchCompany(c.id).then((next) => navigate(homePath(next)))}
          >
            {c.name}
          </Menu.Item>
        ))}
      </Menu.Dropdown>
    </Menu>
  )
}

/** Foot of the rail: whether the company's M-Pesa (Daraja) integration is set up. Shown to those who manage the M-Pesa settings. */
function MpesaStatus() {
  const { data } = useQuery({ queryKey: ['mpesa'], queryFn: () => api<MpesaConfig>('/company/mpesa'), staleTime: 60_000 })
  if (!data) return null
  if (data.configured) {
    return (
      <Box className="tenms-rail-status">
        <Group justify="space-between" gap="xs" wrap="nowrap">
          <Group gap={6} wrap="nowrap">
            <span className="tenms-status-dot" aria-hidden />
            <Text span inherit fw={550}>
              M-Pesa Paybill
            </Text>
          </Group>
          <Text span inherit fw={600} c="var(--tenms-credit)">
            Connected
          </Text>
        </Group>
        <Text size="xs" c="var(--tenms-rail-dim)" mt={4}>
          {data.shortcode ? `Paybill ${data.shortcode}: payments post automatically` : 'Payments post automatically'}
        </Text>
      </Box>
    )
  }
  return (
    <Link to="/settings/mpesa" className="tenms-rail-status">
      <Group justify="space-between" gap="xs" wrap="nowrap">
        <Group gap={6} wrap="nowrap">
          <span className="tenms-status-dot" data-off aria-hidden />
          <Text span inherit fw={550}>
            M-Pesa Paybill
          </Text>
        </Group>
        <Text span inherit fw={600} c="var(--tenms-rail-dim)">
          Not connected
        </Text>
      </Group>
      <Text size="xs" c="var(--tenms-rail-dim)" mt={4}>
        Set up Daraja so payments post automatically
      </Text>
    </Link>
  )
}

export function BackOfficeShell() {
  const { me, logout } = useAuth()
  const [opened, { toggle, close }] = useDisclosure()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  useEffect(() => close(), [pathname, close])
  const active = me?.companies.find((c) => c.id === me.active_company_id)
  const staff = Boolean(active && active.role !== 'tenant')
  const { can } = usePermissions()
  const admin = active?.role === 'company_admin'
  const allowed = (item: NavItem) => (!item.perm || [item.perm].flat().some(can)) && (!item.adminOnly || admin)
  // Nav badges: a draft run waiting to be issued, payments waiting in Suspense, open maintenance requests.
  const runs = useQuery({ queryKey: ['billing-runs'], queryFn: () => api<BillingRunSummary[]>('/billing-runs'), enabled: staff, staleTime: 60_000 })
  const dashboard = useQuery({ ...dashboardQuery(DASHBOARD_MONTHS), enabled: staff && can('dashboard.view'), staleTime: 60_000 })
  const inbox = useQuery({ queryKey: ['inbox'], queryFn: () => api<Inbox>('/inbox'), enabled: admin, staleTime: 60_000 })
  const myEmployee = useQuery(myEmployeeQuery(active?.id ?? null, staff && Boolean(active?.hr_enabled)))
  if (!me) return null

  const unread = inbox.data?.unread ?? 0
  const hasDraft = Boolean(runs.data?.some((r) => r.status === 'draft'))
  const unmatched = dashboard.data?.unmatched_payments.count ?? 0
  const openRequests = dashboard.data?.open_maintenance ?? 0
  const badges: Record<string, ReactNode> = {
    '/inbox':
      unread > 0 ? (
        <NavBadge tone="count" srText={`, ${unread} unread`}>
          {unread}
        </NavBadge>
      ) : null,
    '/billing': hasDraft ? (
      <NavBadge tone="draft" srText=", a draft run is waiting">
        Draft
      </NavBadge>
    ) : null,
    '/payments':
      unmatched > 0 ? (
        <NavBadge tone="count" srText={`, ${unmatched} unmatched`}>
          {unmatched}
        </NavBadge>
      ) : null,
    '/maintenance':
      openRequests > 0 ? (
        <NavBadge tone="count" srText={`, ${openRequests} open`}>
          {openRequests}
        </NavBadge>
      ) : null,
  }

  const operations = active ? OPERATIONS.filter(allowed) : []
  const hr = active?.hr_enabled ? [...HR.filter(allowed), ...(myEmployee.data ? [MY_PAYSLIPS] : [])] : []
  const settings = active ? SETTINGS.filter(allowed) : []
  const destinations = [...operations, ...hr, ...settings, ...(me.user.is_platform_admin ? PLATFORM : [])]
  const name = me.user.full_name || me.user.email

  const link = ({ to, label, icon: I }: NavItem) => {
    // The platform overview (/platform) is a parent path of /platform/companies: match it exactly.
    const current = pathname === to || (to !== '/platform' && pathname.startsWith(`${to}/`))
    return (
      <NavLink
        key={to}
        component={Link}
        to={to}
        label={label}
        className="tenms-navlink"
        leftSection={<I size={17} stroke={1.75} aria-hidden />}
        rightSection={badges[to]}
        active={current}
        aria-current={current ? 'page' : undefined}
      />
    )
  }
  return (
    <AppShell
      layout="alt"
      header={{ height: 64 }}
      navbar={{ width: 256, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding={{ base: 'sm', sm: 'md', lg: 'lg' }}
    >
      <QuickSearch destinations={destinations} />
      <AppShell.Header className="tenms-topbar" withBorder={false}>
        <Group h="100%" px={{ base: 'md', sm: 'lg' }} justify="space-between" wrap="nowrap" gap="sm">
          <Group gap="sm" wrap="nowrap" miw={0}>
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Toggle navigation" />
            <Group gap={8} wrap="nowrap" hiddenFrom="sm">
              <BrandLogo variant="mark" height={28} />
              <Text className="tenms-wordmark" fz={20}>
                TenMS
              </Text>
            </Group>
            <Group gap={10} wrap="nowrap" visibleFrom="sm">
              <Clock />
            </Group>
          </Group>
          <Group gap={10} wrap="nowrap">
            <UnstyledButton className="tenms-search-btn" onClick={() => spotlight.open()} visibleFrom="md" aria-label="Quick search">
              <IconSearch size={14} stroke={2} aria-hidden />
              <span>Quick search…</span>
              <kbd className="tenms-kbd">{quickSearchKeys()}</kbd>
            </UnstyledButton>
            <ActionIcon variant="default" size="lg" hiddenFrom="md" aria-label="Quick search" onClick={() => spotlight.open()}>
              <IconSearch size={17} stroke={1.75} />
            </ActionIcon>
            <ColorSchemeButton />
            <Menu position="bottom-end" width={240}>
              <Menu.Target>
                <UserPill name={name} aria-label="User menu" />
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Label>{me.user.email}</Menu.Label>
                {hasTenantRole(active) && (
                  <Menu.Item component={Link} to="/portal" leftSection={<IconHome size={14} />}>
                    My tenancy
                  </Menu.Item>
                )}
                <Menu.Item leftSection={<IconLogout size={14} />} onClick={() => void logout().then(() => navigate('/login'))}>
                  Log out
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Navbar className="tenms-rail" withBorder={false}>
        <AppShell.Section className="tenms-rail-brand" p="md">
          <Group justify="space-between" wrap="nowrap">
            <Group renderRoot={(props) => <Link to="/" {...props} />} gap={10} wrap="nowrap" c="inherit" miw={0} style={{ textDecoration: 'none' }}>
              <BrandLogo variant="mark" height={34} />
              <Box miw={0}>
                <Text className="tenms-wordmark" fz={18}>
                  TenMS
                </Text>
                {active && (
                  <Text className="tenms-brand-company" truncate>
                    {active.name}
                  </Text>
                )}
              </Box>
            </Group>
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" color="var(--tenms-rail-text)" aria-label="Close navigation" />
          </Group>
          <CompanySwitcher me={me} active={active} />
        </AppShell.Section>
        <AppShell.Section grow component={ScrollArea} px="sm" py="md">
          <nav aria-label="Main">
            {active && (
              <>
                <Box>{operations.map(link)}</Box>
                {hr.length > 0 && <RailGroup label="HR & Payroll">{hr.map(link)}</RailGroup>}
                <RailGroup label="Settings">{settings.map(link)}</RailGroup>
              </>
            )}
            {me.user.is_platform_admin && <RailGroup label="Platform">{PLATFORM.map(link)}</RailGroup>}
          </nav>
        </AppShell.Section>
        {active && can('settings.mpesa') && (
          <AppShell.Section>
            <MpesaStatus />
          </AppShell.Section>
        )}
      </AppShell.Navbar>
      <AppShell.Main>
        <Box maw={1280} mx="auto" className="tenms-main-col">
          <Box key={pathname} className="tenms-page">
            <Outlet key={me.active_company_id ?? 'none'} />
          </Box>
          <Copyright />
        </Box>
      </AppShell.Main>
    </AppShell>
  )
}
