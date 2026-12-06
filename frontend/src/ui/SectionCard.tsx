import { Box, Group, Text, Title } from '@mantine/core'
import type { ReactNode } from 'react'

export interface SectionCardProps {
  /** Section heading (h2). Omit for a bare panel. */
  title?: ReactNode
  /** One line under the heading. */
  description?: ReactNode
  /** Controls on the heading row (filters, a secondary button). */
  actions?: ReactNode
  /** Set when the body is a DataTable so rows run edge to edge. */
  flush?: boolean
  children: ReactNode
}

/** A white card with a hairline border and soft shadow. Never nest one inside another. */
export function SectionCard({ title, description, actions, flush = false, children }: SectionCardProps) {
  const hasHead = title || actions
  return (
    <Box component="section" className="tenms-section">
      {hasHead && (
        <Group className="tenms-section-head" justify="space-between" align="center" gap="sm" px="md" py="sm" wrap="wrap">
          <Box miw={0}>
            {title && (
              <Title order={2} fz="h4">
                {title}
              </Title>
            )}
            {description && (
              <Text c="dimmed" size="sm" mt={2}>
                {description}
              </Text>
            )}
          </Box>
          {actions && <Group gap="xs">{actions}</Group>}
        </Group>
      )}
      <Box p={flush ? 0 : 'md'}>{children}</Box>
    </Box>
  )
}
