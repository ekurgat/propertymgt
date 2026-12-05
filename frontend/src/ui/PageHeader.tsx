import { Anchor, Box, Group, Text, Title } from '@mantine/core'
import { IconArrowLeft } from '@tabler/icons-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

export interface PageHeaderProps {
  /** Page title, rendered as the page's only h1-level heading (Title order 2 visually). */
  title: ReactNode
  /** One line under the title: what this page is for, or the record's context. */
  description?: ReactNode
  /** Right-aligned controls. Put the page's one primary (filled) action last. */
  actions?: ReactNode
  /** Optional link back to the parent list, shown above the title. */
  back?: { to: string; label: string }
}

/** Top of every back-office page: optional back link, title, description, actions. */
export function PageHeader({ title, description, actions, back }: PageHeaderProps) {
  return (
    <Box component="header" mb="lg">
      {back && (
        <Anchor component={Link} to={back.to} size="sm" underline="hover" c="dimmed" mb={6} display="inline-flex" style={{ alignItems: 'center', gap: 4 }}>
          <IconArrowLeft size={14} stroke={1.75} aria-hidden />
          {back.label}
        </Anchor>
      )}
      <Group justify="space-between" align="flex-end" gap="md" wrap="wrap">
        <Box miw={0} style={{ flex: '1 1 260px' }}>
          <Title order={1} fz="h2">
            {title}
          </Title>
          {description && (
            <Text c="dimmed" size="sm" mt={4} maw="70ch">
              {description}
            </Text>
          )}
        </Box>
        {actions && (
          <Group gap="sm" wrap="wrap">
            {actions}
          </Group>
        )}
      </Group>
    </Box>
  )
}
