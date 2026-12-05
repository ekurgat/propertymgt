import { Box, Stack, Text, Title } from '@mantine/core'
import { IconCheck } from '@tabler/icons-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

const FEATURES = ['Rent & invoices', 'Water billing', 'M-Pesa payments']

/**
 * Public pages (sign in, sign up, invites, password reset, approval states).
 * Ink column with the TenMS statement on desktop; a slim ink band on phones.
 */
export function AuthShell({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <Box className="tenms-auth">
      <Box component="aside" className="tenms-auth-aside">
        <Text className="tenms-wordmark" component={Link} to="/login" c="inherit" style={{ textDecoration: 'none' }}>
          TenMS
        </Text>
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
        <Stack gap="lg" w="100%" maw={400}>
          <div>
            <Title order={1} fz="h2">
              {title}
            </Title>
            {subtitle && (
              <Text c="dimmed" size="sm" mt={6}>
                {subtitle}
              </Text>
            )}
          </div>
          {children}
        </Stack>
      </Box>
    </Box>
  )
}
