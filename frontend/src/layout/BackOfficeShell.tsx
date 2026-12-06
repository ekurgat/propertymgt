import {
  ActionIcon,
  AppShell,
  Avatar,
  Box,
  Burger,
  Group,
  Menu,
  NavLink,
  ScrollArea,
  Select,
  Text,
  UnstyledButton,
  useComputedColorScheme,
  useMantineColorScheme,
} from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import {
  IconBuildingCommunity,
  IconBuildingSkyscraper,
  IconChartBar,
  IconDeviceMobileDollar,
  IconCash,
  IconFileImport,
  IconFileInvoice,
  IconHome,
  IconGauge,
  IconLayoutDashboard,
  IconLogout,
  IconMoon,
  IconReceipt2,
  IconSettings,
  IconSun,
  IconUsers,
  IconUsersGroup,
  type Icon,
} from '@tabler/icons-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { hasTenantRole, homePath } from '../auth/home'

function Clock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(t)
  }, [])
  return (
    <Text size="sm" c="dimmed" visibleFrom="sm" style={{ fontVariantNumeric: 'tabular-nums' }}>
      {now.toLocaleString('en-KE', { dateStyle: 'medium', timeStyle: 'short' })}
    </Text>
  )
}

interface NavItem {
  to: string
  label: string
  icon: Icon
}

const OPERATIONS: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: IconLayoutDashboard },
  { to: '/properties', label: 'Properties', icon: IconBuildingCommunity },
  { to: '/tenants', label: 'Tenants', icon: IconUsers },
  { to: '/readings', label: 'Meter readings', icon: IconGauge },
  { to: '/billing', label: 'Billing', icon: IconReceipt2 },
  { to: '/invoices', label: 'Invoices', icon: IconFileInvoice },
  { to: '/payments', label: 'Payments', icon: IconCash },
  { to: '/reports', label: 'Reports', icon: IconChartBar },
]
const SETTINGS: NavItem[] = [
  { to: '/settings/company', label: 'Company', icon: IconSettings },
  { to: '/settings/staff', label: 'Staff', icon: IconUsersGroup },
]
/** Settings items for company admins only. */
const ADMIN_SETTINGS: NavItem[] = [
  { to: '/settings/mpesa', label: 'M-Pesa', icon: IconDeviceMobileDollar },
  { to: '/settings/import', label: 'Import', icon: IconFileImport },
]
const PLATFORM: NavItem[] = [{ to: '/platform/companies', label: 'Companies', icon: IconBuildingSkyscraper }]

function RailGroup({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Box component="section" aria-label={label}>
      <Text className="tenms-rail-group">{label}</Text>
      {children}
    </Box>
  )
}

export function BackOfficeShell() {
  const { me, logout, switchCompany } = useAuth()
  const [opened, { toggle, close }] = useDisclosure()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { setColorScheme } = useMantineColorScheme()
  const computed = useComputedColorScheme('light', { getInitialValueInEffect: true })
  useEffect(() => close(), [pathname, close])
  if (!me) return null
  const active = me.companies.find((c) => c.id === me.active_company_id)
  const link = ({ to, label, icon: I }: NavItem) => {
    const current = pathname === to || pathname.startsWith(`${to}/`)
    return (
      <NavLink
        key={to}
        component={Link}
        to={to}
        label={label}
        className="tenms-navlink"
        leftSection={<I size={18} stroke={1.75} aria-hidden />}
        active={current}
        aria-current={current ? 'page' : undefined}
      />
    )
  }
  return (
    <AppShell
      layout="alt"
      header={{ height: 52 }}
      navbar={{ width: 248, breakpoint: 'sm', collapsed: { mobile: !opened } }}
      padding={{ base: 'md', sm: 'lg' }}
    >
      <AppShell.Header className="tenms-topbar" withBorder={false}>
        <Group h="100%" px={{ base: 'md', sm: 'lg' }} justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Toggle navigation" />
            <Text className="tenms-wordmark" hiddenFrom="sm" fz={20}>
              TenMS
            </Text>
            <Clock />
          </Group>
          <Group gap="xs" wrap="nowrap">
            <ActionIcon
              variant="subtle"
              color="gray"
              size="lg"
              aria-label="Toggle color scheme"
              onClick={() => setColorScheme(computed === 'light' ? 'dark' : 'light')}
            >
              {computed === 'light' ? <IconMoon size={18} stroke={1.75} /> : <IconSun size={18} stroke={1.75} />}
            </ActionIcon>
            <Menu position="bottom-end" width={240}>
              <Menu.Target>
                <UnstyledButton aria-label="User menu" px={6} py={4} style={{ borderRadius: 4 }}>
                  <Group gap={8} wrap="nowrap">
                    <Avatar name={me.user.full_name || me.user.email} color="slate" variant="light" size={30} radius="xl" />
                    <Text size="sm" fw={600} visibleFrom="md" maw={180} truncate>
                      {me.user.full_name || me.user.email}
                    </Text>
                  </Group>
                </UnstyledButton>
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
        <AppShell.Section px="md" pt="md" pb="sm">
          <Group justify="space-between" wrap="nowrap">
            <Group renderRoot={(props) => <Link to="/" {...props} />} gap={10} wrap="nowrap" c="inherit" style={{ textDecoration: 'none' }}>
              <span className="tenms-logomark" aria-hidden>
                <IconBuildingCommunity size={18} stroke={2} />
              </span>
              <Text className="tenms-wordmark" span>
                TenMS
              </Text>
            </Group>
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" color="var(--tenms-rail-text)" aria-label="Close navigation" />
          </Group>
          {me.companies.length > 1 ? (
            <Select
              mt="md"
              size="sm"
              aria-label="Company"
              allowDeselect={false}
              value={active ? String(active.id) : null}
              data={me.companies.map((c) => ({ value: String(c.id), label: c.name }))}
              onChange={(v) => v && void switchCompany(Number(v)).then((next) => navigate(homePath(next)))}
            />
          ) : (
            active && (
              <Text mt="sm" size="sm" c="var(--tenms-rail-dim)" truncate>
                {active.name}
              </Text>
            )
          )}
        </AppShell.Section>
        <AppShell.Section grow component={ScrollArea} px="xs" pb="md">
          <nav aria-label="Main">
            {active && (
              <>
                <Box pt={4}>{OPERATIONS.map(link)}</Box>
                <RailGroup label="Settings">
                  {SETTINGS.map(link)}
                  {active.role === 'company_admin' && ADMIN_SETTINGS.map(link)}
                </RailGroup>
              </>
            )}
            {me.user.is_platform_admin && <RailGroup label="Platform">{PLATFORM.map(link)}</RailGroup>}
          </nav>
        </AppShell.Section>
      </AppShell.Navbar>
      <AppShell.Main>
        <Box maw={1200} mx="auto">
          <Box key={pathname} className="tenms-page">
            <Outlet key={me.active_company_id ?? 'none'} />
          </Box>
        </Box>
      </AppShell.Main>
    </AppShell>
  )
}
