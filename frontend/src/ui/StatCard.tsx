import { Box, Group, Progress, Text, type MantineColor } from '@mantine/core'
import type { ReactNode } from 'react'

export interface StatCardProps {
  /** What the figure is, in a few words: "Collected this month". */
  label: ReactNode
  /** The figure. Pass <Money value=... /> for money so it stays tabular. */
  value: ReactNode
  /** Context in the footer, under a hairline: period, comparison, count. */
  hint?: ReactNode
  /** Colours the figure only when the state matters (arrears, credit). */
  tone?: 'default' | 'debit' | 'credit'
  /** A small status chip at the right of the label row (a Badge, a trend chip). */
  badge?: ReactNode
  /** Something beside the figure on its baseline (a secondary figure). */
  aside?: ReactNode
  /** A thin bar under the figure, 0 to 100. */
  progress?: { value: number; color?: MantineColor; label: string }
  /** The footer's action at the right: a CardLink or a small button. */
  action?: ReactNode
  /** A coloured left edge for a card that needs action now. */
  accent?: 'orange'
}

/**
 * A headline figure on a white card: label row (with an optional chip), the figure, an optional
 * progress bar, then a hairline footer with the hint and an optional action. Lay several out in a
 * SimpleGrid.
 */
export function StatCard({ label, value, hint, tone = 'default', badge, aside, progress, action, accent }: StatCardProps) {
  const color = tone === 'debit' ? 'var(--tenms-debit)' : tone === 'credit' ? 'var(--tenms-credit)' : undefined
  return (
    <Box className="tenms-stat" data-accent={accent}>
      <div>
        <Group justify="space-between" align="center" gap="xs" wrap="nowrap">
          <Text fw={600} size="sm" c="dimmed">
            {label}
          </Text>
          {badge}
        </Group>
        <Group justify="space-between" align="baseline" gap="xs" mt={8} wrap="nowrap">
          <Text className="tenms-stat-figure" fw={700} lh={1.15} c={color}>
            {value}
          </Text>
          {aside}
        </Group>
        {progress && (
          <Box className="tenms-stat-bar">
            <Progress value={progress.value} color={progress.color ?? 'slate'} size="sm" radius="xl" aria-label={progress.label} />
          </Box>
        )}
      </div>
      {(hint || action) && (
        <Group className="tenms-stat-footer" justify="space-between" align="center" gap="xs" wrap="nowrap">
          <Text size="xs" c="dimmed" lh={1.45} miw={0}>
            {hint}
          </Text>
          {action}
        </Group>
      )}
    </Box>
  )
}
