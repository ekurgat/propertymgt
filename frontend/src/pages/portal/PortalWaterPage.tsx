import { Alert, Box, SimpleGrid, Skeleton, Stack, Text } from '@mantine/core'
import { AreaChart } from '@mantine/charts'
import { IconDroplet } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { api } from '../../api/client'
import type { PortalReading, PortalWater, PortalWaterTenancy } from '../../api/types'
import { formatDate } from '../../dates'
import { Dash, DataTable, EmptyState, PageHeader, RowKey, SectionCard, StatCard, type DataColumn } from '../../ui'
import { plural } from '../payments/payments'
import { portalKeys } from './portal'

const m3 = (v: string) => `${v} m³`

const readingColumns: DataColumn<PortalReading>[] = [
  { key: 'date', label: 'Date', render: (r) => <RowKey>{formatDate(r.reading_date)}</RowKey> },
  { key: 'value', label: 'Meter reading', numeric: true, render: (r) => m3(r.value) },
  { key: 'consumption', label: 'Used', numeric: true, render: (r) => (r.consumption === null ? <Dash /> : m3(r.consumption)) },
]

/**
 * Consumption per reading, at one fixed scale from zero. Water is a quantity, not money, so it
 * is plotted as a number; every figure printed on the page still comes from the API string.
 * The chart is aria-hidden: the readings table beside it carries the same figures.
 */
function ConsumptionChart({ readings }: { readings: PortalReading[] }) {
  const points = readings.filter((r) => r.consumption !== null).map((r) => ({ date: dayjs(r.reading_date).format('D MMM YY'), used: Number(r.consumption) }))
  if (points.length < 2)
    return (
      <Text size="sm" c="dimmed">
        The trend appears once there are two billed readings.
      </Text>
    )
  return (
    <Box aria-hidden>
      <AreaChart
        h={220}
        data={points}
        dataKey="date"
        series={[{ name: 'used', label: 'Used', color: 'var(--tenms-chart-ink)' }]}
        curveType="linear"
        withGradient={false}
        fillOpacity={0.12}
        strokeWidth={2}
        valueFormatter={(v) => `${v} m³`}
        yAxisProps={{ width: 40, domain: [0, 'auto'] }}
        gridAxis="x"
        strokeDasharray="0"
        tickLine="none"
      />
    </Box>
  )
}

function TenancyWater({ t, many }: { t: PortalWaterTenancy; many: boolean }) {
  const billed = t.readings.filter((r) => r.consumption !== null).length
  return (
    <SectionCard
      title={many ? `Water: ${t.unit_label}, ${t.property_name}` : 'Water use'}
      description={`${m3(t.total_consumption)} over ${plural(billed, 'billed reading')}${t.end_date ? `, until ${formatDate(t.end_date)}` : ''}.`}
      flush
    >
      {t.readings.length === 0 ? (
        <EmptyState icon={<IconDroplet size={20} stroke={1.75} />} title="No meter readings yet" description="Readings appear here once your property manager records them, usually before each billing day." />
      ) : (
        <>
          <Box p="md">
            <ConsumptionChart readings={t.readings} />
          </Box>
          <Box style={{ borderTop: '1px solid var(--tenms-rule)' }}>
            <DataTable caption={`Meter readings, ${t.unit_label}`} minWidth={420} rows={[...t.readings].reverse()} rowKey={(r) => r.reading_date} columns={readingColumns} />
          </Box>
        </>
      )}
    </SectionCard>
  )
}

export function PortalWaterPage() {
  const { data, isLoading, isError } = useQuery({ queryKey: portalKeys.water, queryFn: () => api<PortalWater>('/portal/water') })
  const header = <PageHeader title="Water" description="Your water meter readings and how much you used between them. Water is billed on your monthly invoice." />
  if (isError)
    return (
      <>
        {header}
        <Alert color="red" variant="light">
          Could not load your water readings.
        </Alert>
      </>
    )
  if (isLoading || !data)
    return (
      <>
        {header}
        <Skeleton height={320} />
      </>
    )
  const readingCount = data.tenancies.reduce((n, t) => n + t.readings.length, 0)
  return (
    <>
      {header}
      <Stack gap="lg">
        <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }} spacing={{ base: 'md', sm: 'lg' }}>
          <StatCard label="Total consumption" value={m3(data.total_consumption)} hint={readingCount ? `Across ${plural(readingCount, 'reading')}` : 'No readings yet'} />
        </SimpleGrid>
        {data.tenancies.length === 0 ? (
          <SectionCard title="Water use">
            <EmptyState icon={<IconDroplet size={20} stroke={1.75} />} title="No meter readings yet" description="Readings appear here once you have a tenancy and your property manager records your meter." />
          </SectionCard>
        ) : (
          data.tenancies.map((t) => <TenancyWater key={t.tenancy_id} t={t} many={data.tenancies.length > 1} />)
        )}
      </Stack>
    </>
  )
}
