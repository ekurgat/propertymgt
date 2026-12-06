import { Alert, SimpleGrid, Skeleton, Stack } from '@mantine/core'
import { useQuery } from '@tanstack/react-query'
import { api } from '../../api/client'
import type { ExecutiveProperty, ExecutiveReport as Executive, MonthFigures } from '../../api/types'
import { formatDate, formatMonth } from '../../dates'
import { formatKsh, toCents } from '../../format'
import { DataTable, Money, PdfPreviewButton, RowKey, SectionCard, StatCard, type DataColumn } from '../../ui'
import { plural } from '../payments/payments'
import { sumCents } from './paths'

const propertyColumns: DataColumn<ExecutiveProperty>[] = [
  { key: 'property', label: 'Property', render: (r) => <RowKey to={`/properties/${r.property_id}`}>{r.property_name}</RowKey> },
  { key: 'units', label: 'Let', numeric: true, render: (r) => `${r.occupied} / ${r.units}` },
  { key: 'rate', label: 'Occupancy', numeric: true, render: (r) => `${r.occupancy_rate}%` },
  { key: 'expected', label: 'Expected / month', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.expected_monthly} /> },
  { key: 'billed', label: 'Billed', numeric: true, render: (r) => <Money value={r.billed_this_month} /> },
  { key: 'collected', label: 'Collected', numeric: true, render: (r) => <Money value={r.collected_this_month} /> },
  { key: 'arrears', label: 'Arrears', numeric: true, render: (r) => <Money value={r.arrears} kind="arrears" /> },
]

const monthColumns: DataColumn<MonthFigures>[] = [
  { key: 'month', label: 'Month', render: (m) => <RowKey>{formatMonth(m.month)}</RowKey> },
  { key: 'billed', label: 'Billed', numeric: true, render: (m) => <Money value={m.billed} /> },
  { key: 'collected', label: 'Collected', numeric: true, render: (m) => <Money value={m.collected} /> },
]

export function ExecutiveReport() {
  const query = useQuery({ queryKey: ['reports', 'executive'], queryFn: () => api<Executive>('/reports/executive') })
  if (query.isError)
    return (
      <Alert color="red" variant="light">
        Could not load the executive summary.
      </Alert>
    )
  if (!query.data)
    return (
      <SimpleGrid cols={{ base: 2, md: 4 }} spacing="sm">
        {Array.from({ length: 8 }, (_, i) => (
          <Skeleton key={i} height={88} radius="md" />
        ))}
      </SimpleGrid>
    )
  const { portfolio: p, properties, collections_by_month: months, as_at } = query.data
  return (
    <Stack gap="md">
      <SimpleGrid cols={{ base: 2, md: 4 }} spacing="sm">
        <StatCard label="Occupancy" value={`${p.occupancy_rate}%`} hint={`${p.occupied} of ${p.units} units let in ${plural(p.properties, 'property', 'properties')}`} />
        <StatCard label="Expected a month" value={<Money value={p.expected_monthly} />} hint="Rent and recurring charges of let units" />
        <StatCard
          label="Collected this month"
          value={<Money value={p.collected_this_month} />}
          tone="credit"
          hint={`Of ${formatKsh(p.billed_this_month)} billed${p.collection_rate !== null ? ` (${p.collection_rate}%)` : ''}`}
        />
        <StatCard label="Arrears" value={<Money value={p.arrears_total} />} tone={toCents(p.arrears_total) > 0 ? 'debit' : 'default'} hint={`${formatKsh(p.arrears_90_plus)} over 90 days`} />
        <StatCard label="Deposits held" value={<Money value={p.deposits_held} />} hint="Paid less applied and refunded" />
        <StatCard label="Vacant units" value={p.vacant} hint={p.vacant ? 'Ready to let' : 'Fully let'} />
        <StatCard label="Open requests" value={p.open_maintenance} hint="Maintenance and complaints, open or in progress" />
        <StatCard label="Urgent requests" value={p.urgent_maintenance} tone={p.urgent_maintenance > 0 ? 'debit' : 'default'} hint="Open with urgent priority" />
      </SimpleGrid>
      <SectionCard
        flush
        title="By property"
        description={`As at ${formatDate(as_at)}. Billed ${formatKsh(sumCents(properties, (r) => r.billed_this_month))}, collected ${formatKsh(sumCents(properties, (r) => r.collected_this_month))}, arrears ${formatKsh(sumCents(properties, (r) => r.arrears))}.`}
        actions={<PdfPreviewButton path="/reports/executive" title="Executive summary" />}
      >
        <DataTable caption="Executive summary by property" minWidth={820} rows={properties} rowKey={(r) => r.property_id} columns={propertyColumns} />
      </SectionCard>
      <SectionCard flush title="Last 6 months" description="Billed and collected per month, oldest first.">
        <DataTable caption="Billed and collected by month" minWidth={420} rows={months} rowKey={(m) => m.month} columns={monthColumns} pageSize={0} />
      </SectionCard>
    </Stack>
  )
}
