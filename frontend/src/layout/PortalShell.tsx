import { ActionIcon, AppShell, Box, Group, Menu, Text, UnstyledButton, useComputedColorScheme, useMantineColorScheme } from '@mantine/core'
import { IconBuilding, IconCheck, IconDroplet, IconFileInvoice, IconHome, IconLayoutDashboard, IconLogout, IconMoon, IconReceipt2, IconSun, IconUserCircle, type Icon } from '@tabler/icons-react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { activeMembership, homePath, isTenantOnly } from '../auth/home'
import { useIsPhone } from '../ui'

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
]

const isCurrent = (pathname: string, to: string) => (to === '/portal' ? pathname === '/portal' || pathname === '/portal/' : pathname.startsWith(to))

/**
 * Tenant portal chrome: an ink masthead (company name, nav from `sm` up, scheme toggle, account
 * menu) and, on phones, an ink tab bar at the foot of the screen with the same four destinations.
 */
export function PortalShell() {
  const { me, logout, switchCompany } = useAuth()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const phone = useIsPhone()
  const { setColorScheme } = useMantineColorScheme()
  const computed = useComputedColorScheme('light', { getInitialValueInEffect: true })
  if (!me) return null
  const active = activeMembership(me)
  const navLinks = (className: string, withIcon: boolean) =>
    PORTAL_NAV.map(({ to, label, icon: I }) => {
      const current = isCurrent(pathname, to)
      return (
        <Link key={to} to={to} className={className} aria-current={current ? 'page' : undefined}>
          {withIcon && <I size={20} stroke={1.75} aria-hidden />}
          <span>{label}</span>
        </Link>
      )
    })

  return (
    <AppShell header={{ height: 56 }} footer={{ height: 64, collapsed: !phone }} padding={{ base: 'md', sm: 'lg' }}>
      <AppShell.Header className="tenms-portal-bar" withBorder={false}>
        <Group h="100%" px={{ base: 'md', sm: 'lg' }} justify="space-between" wrap="nowrap" gap="md" maw={1248} mx="auto">
          <Group gap="lg" wrap="nowrap" miw={0}>
            <Text component={Link} to="/portal" className="tenms-portal-company" truncate maw={{ base: 200, sm: 220 }}>
              {active?.name ?? 'TenMS'}
            </Text>
            {!phone && (
              <nav aria-label="Portal" className="tenms-portal-nav">
                {navLinks('tenms-portal-link', false)}
              </nav>
            )}
          </Group>
          <Group gap={4} wrap="nowrap">
            <ActionIcon
              className="tenms-portal-icon tenms-tap"
              size="lg"
              aria-label="Toggle color scheme"
              onClick={() => setColorScheme(computed === 'light' ? 'dark' : 'light')}
            >
              {computed === 'light' ? <IconMoon size={18} stroke={1.75} /> : <IconSun size={18} stroke={1.75} />}
            </ActionIcon>
            <Menu position="bottom-end" width={260}>
              <Menu.Target>
                <UnstyledButton aria-label="Account menu" className="tenms-portal-icon tenms-tap" px={6} py={4}>
                  <Group gap={8} wrap="nowrap" justify="center">
                    <IconUserCircle size={22} stroke={1.5} />
                    <Text size="sm" fw={600} visibleFrom="md" maw={180} truncate>
                      {me.user.full_name || me.user.email}
                    </Text>
                  </Group>
                </UnstyledButton>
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
                <Menu.Item leftSection={<IconLogout size={14} />} onClick={() => void logout().then(() => navigate('/login'))}>
                  Log out
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Main>
        <Box maw={1200} mx="auto">
          <Outlet key={me.active_company_id ?? 'none'} />
          <Box component="footer" className="tenms-portal-footer">
            <Text className="tenms-wordmark" fz={16} c="dimmed">
              TenMS
            </Text>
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
