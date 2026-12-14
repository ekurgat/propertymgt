import { AppShell, Box, Group, Menu, Text, VisuallyHidden } from '@mantine/core'
import { IconBuilding, IconBuildingSkyscraper, IconCheck, IconDroplet, IconFileInvoice, IconHome, IconLayoutDashboard, IconLogout, IconReceipt2, IconTool, type Icon } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { PortalMaintenanceRequest, PortalOverview } from '../api/types'
import { maintenanceKeys } from '../pages/maintenance/maintenance'
import { useAuth } from '../auth/AuthProvider'
import { activeMembership, homePath, isTenantOnly } from '../auth/home'
import { portalKeys } from '../pages/portal/portal'
import { useIsPhone } from '../ui'
import { ColorSchemeButton, UserPill } from './TopBar'
import { BrandLogo } from '../components/BrandLogo'
import { Copyright } from '../ui/Copyright'

interface PortalNavItem {
  to: string
  label: string
  icon: Icon
}

const PORTAL_NAV: PortalNavItem[] = [
  { to: '/portal', label: 'Overview', icon: IconHome },
  { to: '/portal/invoices', label: 'Invoices', icon: IconFileInvoice },
  { to: '/portal/payments', label: 'Payments', icon: IconReceipt2 },
  { to: '/portal/water', label: 'Water', icon: IconDroplet },
  { to: '/portal/requests', label: 'Requests', icon: IconTool },
]

const isCurrent = (pathname: string, to: string) => (to === '/portal' ? pathname === '/portal' || pathname === '/portal/' : pathname.startsWith(to))

/**
 * Tenant portal chrome: the back office's translucent top bar (brand tile and company name, pill
 * nav from `sm` up, bordered scheme toggle, user pill and account menu) and, on phones, a slate tab
 * bar at the foot of the screen with the same five destinations.
 */
export function PortalShell() {
  const { me, logout, switchCompany } = useAuth()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const phone = useIsPhone()
  // Shares the overview page's cache entry: has_logo decides between the logo and the name.
  const overview = useQuery({ queryKey: portalKeys.overview, queryFn: () => api<PortalOverview>('/portal/overview'), enabled: Boolean(me) })
  // The small number on Requests: requests the office logged or changed since the tenant last opened them.
  const requests = useQuery({ queryKey: maintenanceKeys.portalUnseen, queryFn: () => api<PortalMaintenanceRequest[]>('/portal/maintenance'), enabled: Boolean(me), staleTime: 60_000 })
  const unseen = requests.data?.filter((r) => r.unseen_update).length ?? 0
  const [logoFailed, setLogoFailed] = useState(false)
  if (!me) return null
  const active = activeMembership(me)
  const companyName = active?.name ?? 'TenMS'
  const navLinks = (className: string, withIcon: boolean) =>
    PORTAL_NAV.map(({ to, label, icon: I }) => {
      const current = isCurrent(pathname, to)
      return (
        <Link key={to} to={to} className={className} aria-current={current ? 'page' : undefined}>
          {withIcon && <I size={20} stroke={1.75} aria-hidden />}
          <span>{label}</span>
          {to === '/portal/requests' && unseen > 0 && (
            <>
              <span className="tenms-portal-badge" aria-hidden>
                {unseen}
              </span>
              <VisuallyHidden>
                , {unseen} with an update from the office
              </VisuallyHidden>
            </>
          )}
        </Link>
      )
    })

  return (
    <AppShell header={{ height: 64 }} footer={{ height: 'calc(64px + env(safe-area-inset-bottom, 0px))', collapsed: !phone }} padding={{ base: 'sm', sm: 'md', lg: 'lg' }}>
      <AppShell.Header className="tenms-topbar" withBorder={false}>
        <Group h="100%" px={{ base: 'md', sm: 'lg' }} justify="space-between" wrap="nowrap" gap="md" maw={1280} mx="auto">
          <Group gap="lg" wrap="nowrap" miw={0}>
            <Text component={Link} to="/portal" className="tenms-portal-company" truncate maw={{ base: 220, sm: 260 }}>
              {overview.data?.company.has_logo && !logoFailed ? (
                <span className="tenms-portal-logo">
                  <img src="/api/portal/company/logo" alt={companyName} onError={() => setLogoFailed(true)} />
                </span>
              ) : (
                <>
                  <span aria-hidden>
                    <BrandLogo variant="mark" height={30} />
                  </span>
                  <span>{companyName}</span>
                </>
              )}
            </Text>
            {!phone && (
              <nav aria-label="Portal" className="tenms-portal-nav">
                {navLinks('tenms-portal-link', false)}
              </nav>
            )}
          </Group>
          <Group gap={10} wrap="nowrap">
            <ColorSchemeButton className="tenms-tap" />
            <Menu position="bottom-end" width={260} classNames={{ item: 'tenms-portal-menu-item' }}>
              <Menu.Target>
                <UserPill name={me.user.full_name || me.user.email} aria-label="Account menu" className="tenms-tap" />
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Label>{me.user.email}</Menu.Label>
                {me.companies.length > 1 && (
                  <>
                    <Menu.Divider />
                    <Menu.Label>Switch company</Menu.Label>
                    {me.companies.map((c) => (
                      <Menu.Item
                        key={c.id}
                        leftSection={c.id === active?.id ? <IconCheck size={14} /> : <IconBuilding size={14} />}
                        aria-current={c.id === active?.id ? 'true' : undefined}
                        onClick={() => c.id !== active?.id && void switchCompany(c.id).then((next) => navigate(homePath(next)))}
                      >
                        {c.name}
                      </Menu.Item>
                    ))}
                  </>
                )}
                <Menu.Divider />
                {active && !isTenantOnly(active) && (
                  <Menu.Item component={Link} to="/dashboard" leftSection={<IconLayoutDashboard size={14} />}>
                    Back office
                  </Menu.Item>
                )}
                {me.user.is_platform_admin && (
                  <Menu.Item component={Link} to="/platform" leftSection={<IconBuildingSkyscraper size={14} />}>
                    Platform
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
      <AppShell.Main>
        <Box maw={1280} mx="auto" className="tenms-main-col">
          <Box key={pathname} className="tenms-page">
            <Outlet key={me.active_company_id ?? 'none'} />
          </Box>
          <Box component="footer" className="tenms-portal-footer">
            <Text className="tenms-wordmark" fz={16} c="dimmed">
              TenMS
            </Text>
            <Copyright />
          </Box>
        </Box>
      </AppShell.Main>
      {phone && (
        <AppShell.Footer className="tenms-tabbar" withBorder={false}>
          <nav aria-label="Portal" className="tenms-tabbar-nav">
            {navLinks('tenms-tabbar-link', true)}
          </nav>
        </AppShell.Footer>
      )}
    </AppShell>
  )
}
