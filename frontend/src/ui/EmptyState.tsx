import { Box, Stack, Text } from '@mantine/core'
import type { ReactNode } from 'react'

export interface EmptyStateProps {
  /** What is missing, plainly: "No tenants yet". */
  title: string
  /** What to do about it, or what will appear here once it exists. */
  description?: ReactNode
  /** The action that fills it. Use variant="default": the page header keeps the one marigold action. */
  action?: ReactNode
  /** A Tabler icon element, 20px. */
  icon?: ReactNode
}

/** Empty list or filter result that teaches the next step. Use inside a SectionCard or table cell. */
export function EmptyState({ title, description, action, icon }: EmptyStateProps) {
  return (
    <Stack align="center" gap={6} py="xl" px="md" ta="center">
      {icon && (
        <Box c="dimmed" mb={2} aria-hidden style={{ display: 'flex' }}>
          {icon}
        </Box>
      )}
      <Text className="tenms-condensed" fw={700} size="lg">
        {title}
      </Text>
      {description && (
        <Text size="sm" c="dimmed" maw="52ch">
          {description}
        </Text>
      )}
      {action && <div style={{ marginTop: 8 }}>{action}</div>}
    </Stack>
  )
}
