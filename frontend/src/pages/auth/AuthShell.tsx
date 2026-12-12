import { Box, Group, Stack, Text, Title } from '@mantine/core'
import { IconCheck } from '@tabler/icons-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { BrandLogo } from '../../components/BrandLogo'
import { Copyright } from '../../ui/Copyright'

const FEATURES = ['Rent & invoices', 'Water billing', 'M-Pesa payments']

/**
 * Public pages (sign in, sign up, invites, password reset, approval states).
 * A deep ink column lit with brand teal, carrying the TenMS statement on desktop (a slim band on
 * phones); the form sits on a white card on the page grey.
 */
export function AuthShell({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <Box className="tenms-auth">
      <Box component="aside" className="tenms-auth-aside">
        <Link to="/login" className="tenms-auth-brand">
          <Box visibleFrom="sm">
            <BrandLogo surface="dark" height={150} />
          </Box>
          <Group gap={10} wrap="nowrap" hiddenFrom="sm">
            <BrandLogo variant="mark" surface="dark" height={30} />
            <Text className="tenms-wordmark" span>
              TenMS
            </Text>
          </Group>
        </Link>
        <Box className="tenms-auth-statement" visibleFrom="sm">
          <Text className="tenms-auth-headline">Rent, utilities and tenants, all in one place.</Text>
          <ul className="tenms-auth-features">
            {FEATURES.map((f) => (
              <li key={f}>
                <IconCheck size={16} stroke={2.25} aria-hidden />
                {f}
              </li>
            ))}
          </ul>
        </Box>
      </Box>
      <Box component="main" className="tenms-auth-main">
        <Stack gap="lg" className="tenms-auth-card">
          <div>
            <Box mb="md" style={{ display: 'flex', justifyContent: 'center' }}>
              <BrandLogo variant="mark" height={44} />
            </Box>
            <Title order={1} fz="h3" ta="center">
              {title}
            </Title>
            {subtitle && (
              <Text c="dimmed" size="sm" mt={6} ta="center">
                {subtitle}
              </Text>
            )}
          </div>
          {children}
        </Stack>
        <Copyright />
      </Box>
    </Box>
  )
}
