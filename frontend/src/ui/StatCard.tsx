import { Box, Text } from '@mantine/core'
import type { ReactNode } from 'react'

export interface StatCardProps {
  /** What the figure is, in a few words: "Collected this month". */
  label: ReactNode
  /** The figure. Pass <Money value=... /> for money so it stays tabular. */
  value: ReactNode
  /** Context under the figure: period, comparison, count. */
  hint?: ReactNode
  /** Colours the figure only when the state matters (arrears, credit). */
  tone?: 'default' | 'debit' | 'credit'
}

/** A headline figure on a white card with a soft shadow. Lay several out in a SimpleGrid. */
export function StatCard({ label, value, hint, tone = 'default' }: StatCardProps) {
  const color = tone === 'debit' ? 'var(--tenms-debit)' : tone === 'credit' ? 'var(--tenms-credit)' : undefined
  return (
    <Box className="tenms-stat">
      <Text fw={550} size="sm" c="dimmed">
        {label}
      </Text>
      <Text className="tenms-stat-figure" fw={700} lh={1.15} mt={4} c={color}>
        {value}
      </Text>
      {hint && (
        <Text size="xs" c="dimmed" mt={4}>
          {hint}
        </Text>
      )}
    </Box>
  )
}
