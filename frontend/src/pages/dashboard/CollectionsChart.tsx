import { Badge, Box, Group, Table, Text, VisuallyHidden } from '@mantine/core'
import { BarChart } from '@mantine/charts'
import type { MonthFigures } from '../../api/types'
import { formatMonth } from '../../dates'
import { formatKsh, fromCents, toCents } from '../../format'

/** Compact axis tick from cents: "KSh 120k", "KSh 1.2M". Display only. */
function tick(cents: number): string {
  const ksh = Math.round(cents / 100)
  if (ksh >= 1_000_000) {
    const tenths = Math.round(ksh / 100_000)
    return `${Math.floor(tenths / 10)}${tenths % 10 ? `.${tenths % 10}` : ''}M`
  }
  if (ksh >= 1_000) return `${Math.round(ksh / 1_000)}k`
  return String(ksh)
}

export const shortMonth = (iso: string) => formatMonth(iso).replace(/^(\w{3})\w*/, '$1')

interface ChartRow {
  month: string
  label: string
  billed: number
  collected: number
}

interface TooltipEntry {
  payload?: ChartRow
}

function ChartTooltip({ active, payload }: { active?: boolean; payload?: readonly TooltipEntry[] }) {
  const row = payload?.[0]?.payload
  if (!active || !row) return null
  const net = row.collected - row.billed
  return (
    <div className="tenms-chart-tip">
      <Group className="tenms-chart-tip-head" justify="space-between" gap="sm" wrap="nowrap">
        <Text size="xs" fw={700}>
          {row.label}
        </Text>
        <Badge size="sm" color={net >= 0 ? 'teal' : 'amber'}>
          {net >= 0 ? '+' : ''}
          {formatKsh(fromCents(net))} net
        </Badge>
      </Group>
      <Group justify="space-between" gap="md" wrap="nowrap">
        <Text size="xs" c="dimmed">
          Billed
        </Text>
        <Text size="xs" fw={600}>
          {formatKsh(fromCents(row.billed))}
        </Text>
      </Group>
      <Group justify="space-between" gap="md" wrap="nowrap" mt={2}>
        <Text size="xs" c="dimmed">
          Collected
        </Text>
        <Text size="xs" fw={600} c="var(--tenms-collected)">
          {formatKsh(fromCents(row.collected))}
        </Text>
      </Group>
    </div>
  )
}

/** Billed against collected per month as paired bars, with a hidden table carrying the figures. */
export function CollectionsChart({ months }: { months: MonthFigures[] }) {
  // Bars are plotted in cents (integers); labels are formatted from cents, never from floats.
  const data: ChartRow[] = months.map((m) => ({ month: shortMonth(m.month), label: formatMonth(m.month), billed: toCents(m.billed), collected: toCents(m.collected) }))
  return (
    <>
      <Group justify="flex-end" gap="lg" mb="xs" aria-hidden>
        <Group gap={8}>
          <span className="tenms-swatch" style={{ background: 'var(--tenms-chart-billed)' }} />
          <Text size="xs" fw={550}>
            Billed
          </Text>
        </Group>
        <Group gap={8}>
          <span className="tenms-swatch" style={{ background: 'var(--tenms-chart-collected)' }} />
          <Text size="xs" fw={550}>
            Collected
          </Text>
        </Group>
      </Group>
      <Box aria-hidden data-testid="collections-chart">
        <BarChart
          h={220}
          data={data}
          dataKey="month"
          series={[
            { name: 'billed', label: 'Billed', color: 'var(--tenms-chart-billed)' },
            { name: 'collected', label: 'Collected', color: 'var(--tenms-chart-collected)' },
          ]}
          barProps={{ radius: [5, 5, 0, 0], maxBarSize: 36 }}
          // No keyboard layer: the chart is aria-hidden; the hidden table carries the figures.
          barChartProps={{ barGap: 4, accessibilityLayer: false }}
          tooltipProps={{ content: (props) => <ChartTooltip active={props.active} payload={props.payload as readonly TooltipEntry[] | undefined} />, cursor: { fill: 'var(--tenms-subtle)' } }}
          valueFormatter={(v) => formatKsh(fromCents(v))}
          yAxisProps={{ tickFormatter: tick, width: 48 }}
          gridAxis="x"
          strokeDasharray="3 4"
          tickLine="none"
        />
      </Box>
      <VisuallyHidden>
        <Table>
          <caption>Billed and collected by month</caption>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Month</Table.Th>
              <Table.Th>Billed</Table.Th>
              <Table.Th>Collected</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {months.map((m) => (
              <Table.Tr key={m.month}>
                <Table.Td>{formatMonth(m.month)}</Table.Td>
                <Table.Td>{formatKsh(m.billed)}</Table.Td>
                <Table.Td>{formatKsh(m.collected)}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </VisuallyHidden>
    </>
  )
}
