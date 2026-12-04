import { ActionIcon, AppShell, Burger, Group, Menu, NavLink, Select, Text, useComputedColorScheme, useMantineColorScheme } from '@mantine/core'
import { useDisclosure } from '@mantine/hooks'
import { IconLogout, IconMoon, IconSun, IconUser } from '@tabler/icons-react'
import { useEffect, useState } from 'react'
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'

function Clock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(t)
  }, [])
  return (
    <Text size="sm" c="dimmed" visibleFrom="sm">
      {now.toLocaleString('en-KE', { dateStyle: 'medium', timeStyle: 'short' })}
    </Text>
  )
}

export function BackOfficeShell() {
  const { me, logout, switchCompany } = useAuth()
  const [opened, { toggle }] = useDisclosure()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const { setColorScheme } = useMantineColorScheme()
  const computed = useComputedColorScheme('light', { getInitialValueInEffect: true })
  if (!me) return null
  const active = me.companies.find((c) => c.id === me.active_company_id)
  const link = (to: string, label: string) => (
    <NavLink component={Link} to={to} label={label} active={pathname === to || pathname.startsWith(`${to}/`)} />
  )
  return (
    <AppShell header={{ height: 56 }} footer={{ height: 32 }} navbar={{ width: 230, breakpoint: 'sm', collapsed: { mobile: !opened } }} padding="md">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group>
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" aria-label="Toggle navigation" />
            <Text fw={700}>TenMS</Text>
          </Group>
          <Group>
            <Clock />
            {me.companies.length > 1 && (
              <Select
                aria-label="Company"
                w={200}
                allowDeselect={false}
                value={active ? String(active.id) : null}
                data={me.companies.map((c) => ({ value: String(c.id), label: c.name }))}
                onChange={(v) => v && void switchCompany(Number(v)).then(() => navigate('/properties'))}
              />
            )}
            <ActionIcon variant="default" size="lg" aria-label="Toggle color scheme" onClick={() => setColorScheme(computed === 'light' ? 'dark' : 'light')}>
              {computed === 'light' ? <IconMoon size={18} /> : <IconSun size={18} />}
            </ActionIcon>
            <Menu position="bottom-end">
              <Menu.Target>
                <ActionIcon variant="default" size="lg" aria-label="User menu">
                  <IconUser size={18} />
                </ActionIcon>
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Label>{me.user.email}</Menu.Label>
                <Menu.Item leftSection={<IconLogout size={14} />} onClick={() => void logout().then(() => navigate('/login'))}>
                  Log out
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
          </Group>
        </Group>
      </AppShell.Header>
      <AppShell.Navbar p="xs">
        {active && (
          <>
            {link('/dashboard', 'Dashboard')}
            {link('/properties', 'Properties')}
            <NavLink label="Settings" defaultOpened>
              {link('/settings/company', 'Company')}
              {link('/settings/staff', 'Staff')}
            </NavLink>
          </>
        )}
        {me.user.is_platform_admin && (
          <NavLink label="Platform" defaultOpened>
            {link('/platform/companies', 'Companies')}
          </NavLink>
        )}
      </AppShell.Navbar>
      <AppShell.Main>
        <Outlet key={me.active_company_id ?? 'none'} />
      </AppShell.Main>
      <AppShell.Footer>
        <Group h="100%" px="md">
          <Text size="xs" c="dimmed">TenMS</Text>
        </Group>
      </AppShell.Footer>
    </AppShell>
  )
}
