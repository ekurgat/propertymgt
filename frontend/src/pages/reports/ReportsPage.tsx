import { Alert, Button, Group, SimpleGrid, Stack, Tabs, Text } from '@mantine/core'
import { MonthPickerInput } from '@mantine/dates'
import { IconChartBar, IconDownload } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { ArrearsRow, CollectionsRow, OccupancyRow } from '../../api/types'
import { formatMonth, todayISO } from '../../dates'
import { formatKsh, fromCents, toCents } from '../../format'
import { plural } from '../payments/payments'
import { arrearsTotals } from './arrears'
import { DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'

type ReportTab = 'arrears' | 'collections' | 'occupancy'
const TABS: ReportTab[] = ['arrears', 'collections', 'occupancy']

/** A plain link: the session cookie is same-origin, so the browser downloads the CSV itself. */
export function CsvLink({ path }: { path: string }) {
  const href = `/api${path}${path.includes('?') ? '&' : '?'}format=csv`
  return (
    <Button component="a" href={href} download variant="default" size="xs" leftSection={<IconDownload size={14} stroke={2} />}>
      Download CSV
    </Button>
  )
}

function ReportBody<T>({ query, cols, empty, children }: { query: { data?: T[]; isLoading: boolean; isError: boolean }; cols: number; empty: ReactNode; children: (rows: T[]) => ReactNode }) {
  if (query.isLoading) return <TableSkeleton cols={cols} />
  if (query.isError)
    return (
      <Alert color="red" variant="light" m="md">
        Could not load the report.
      </Alert>
    )
  if (!query.data?.length) return <>{empty}</>
  return <>{children(query.data)}</>
}

const sumCents = <T,>(rows: T[], pick: (r: T) => string) => fromCents(rows.reduce((s, r) => s + toCents(pick(r)), 0))

const arrearsColumns: DataColumn<ArrearsRow>[] = [
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) => (
      <Stack gap={0} align="flex-start">
        <Group gap={6} wrap="nowrap">
          <RowKey to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</RowKey>
          {r.tenancy_status === 'ended' && <StatusBadge status="ended" label="Moved out" />}
        </Group>
        <Text size="xs" c="dimmed">
          {r.account_number} · {r.unit_label}, {r.property_name}
        </Text>
      </Stack>
    ),
  },
  { key: 'balance', label: 'Balance', numeric: true, render: (r) => <Money value={r.balance} kind="arrears" /> },
  { key: 'd0', label: '0–30 days', numeric: true, render: (r) => <Money value={r.days_0_30} /> },
  { key: 'd31', label: '31–60 days', numeric: true, render: (r) => <Money value={r.days_31_60} /> },
  { key: 'd61', label: '61–90 days', numeric: true, render: (r) => <Money value={r.days_61_90} /> },
  { key: 'd90', label: 'Over 90 days', numeric: true, render: (r) => <Money value={r.days_90_plus} kind="arrears" /> },
  { key: 'deposit', label: 'Deposit unpaid', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.deposit_outstanding} /> },
]

function ArrearsReport() {
  const query = useQuery({ queryKey: ['reports', 'arrears'], queryFn: () => api<ArrearsRow[]>('/reports/arrears') })
  const t = query.data && arrearsTotals(query.data)
  return (
    <Stack gap="lg">
      {t && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 3 }} spacing={{ base: 'md', sm: 'lg' }}>
          <StatCard
            label="Active tenancies"
            value={<Money value={t.active} />}
            tone={toCents(t.active) > 0 ? 'debit' : 'default'}
            hint={`Unpaid charges of ${plural(t.activeCount, 'current tenant')}, deposits excluded`}
          />
          <StatCard label="Moved out" value={<Money value={t.movedOut} />} hint={`Left owed by ${plural(t.movedOutCount, 'former tenant')}, deposits excluded`} />
          <StatCard label="Deposits unpaid" value={<Money value={t.deposits} />} hint="Deposits billed but not yet covered by payments" />
        </SimpleGrid>
      )}
      <SectionCard
        flush
        title="Arrears"
        description="Tenancies that owe money, aged by the date of the unpaid charge. Payments clear the oldest charges first; unpaid deposits are shown apart."
        actions={<CsvLink path="/reports/arrears" />}
      >
        <ReportBody query={query} cols={6} empty={<EmptyState icon={<IconChartBar size={20} stroke={1.75} />} title="No arrears" description="Every tenancy is paid up." />}>
          {(r) => <DataTable caption="Arrears" minWidth={920} rows={r} rowKey={(x) => x.tenancy_id} columns={arrearsColumns} />}
        </ReportBody>
      </SectionCard>
    </Stack>
  )
}

const collectionsColumns: DataColumn<CollectionsRow>[] = [
  { key: 'month', label: 'Month', render: (r) => <RowKey>{formatMonth(r.month)}</RowKey> },
  { key: 'property', label: 'Property', render: (r) => r.property_name },
  { key: 'billed', label: 'Billed', numeric: true, render: (r) => <Money value={r.billed} /> },
  { key: 'collected', label: 'Collected', numeric: true, render: (r) => <Money value={r.collected} /> },
]

function CollectionsReport() {
  const thisMonth = dayjs(todayISO()).startOf('month')
  const [from, setFrom] = useState<string | null>(thisMonth.subtract(5, 'month').format('YYYY-MM-DD'))
  const [to, setTo] = useState<string | null>(thisMonth.format('YYYY-MM-DD'))
  const params = new URLSearchParams()
  if (from) params.set('from', from)
  if (to) params.set('to', to)
  const path = `/reports/collections${params.toString() ? `?${params}` : ''}`
  const query = useQuery({ queryKey: ['reports', 'collections', { from, to }], queryFn: () => api<CollectionsRow[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  return (
    <SectionCard
      flush
      title="Collections"
      description={
        rows.length
          ? `Billed ${formatKsh(sumCents(rows, (r) => r.billed))}, collected ${formatKsh(sumCents(rows, (r) => r.collected))}. Billed counts new charges by invoice month, deposits excluded.`
          : 'Billed and collected per property and month.'
      }
      actions={<CsvLink path={path} />}
    >
      <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="sm">
        <MonthPickerInput label="From" valueFormat="MMM YYYY" value={from} onChange={setFrom} maxDate={to ?? undefined} clearable w={160} />
        <MonthPickerInput label="To" valueFormat="MMM YYYY" value={to} onChange={setTo} minDate={from ?? undefined} clearable w={160} />
      </Group>
      <ReportBody query={query} cols={4} empty={<EmptyState title="Nothing billed or collected" description="Pick a different range of months." />}>
        {(r) => <DataTable caption="Collections" minWidth={640} rows={r} rowKey={(x) => `${x.month}-${x.property_id}`} columns={collectionsColumns} />}
      </ReportBody>
    </SectionCard>
  )
}

const occupancyColumns: DataColumn<OccupancyRow>[] = [
  { key: 'property', label: 'Property', render: (r) => <RowKey to={`/properties/${r.property_id}`}>{r.property_name}</RowKey> },
  { key: 'units', label: 'Units', numeric: true, render: (r) => r.total_units },
  { key: 'occupied', label: 'Occupied', numeric: true, render: (r) => r.occupied },
  { key: 'vacant', label: 'Vacant', numeric: true, render: (r) => r.vacant },
  { key: 'rate', label: 'Occupancy', numeric: true, render: (r) => `${r.occupancy_rate}%` },
]

function OccupancyReport() {
  const query = useQuery({ queryKey: ['reports', 'occupancy'], queryFn: () => api<OccupancyRow[]>('/reports/occupancy') })
  const rows = query.data ?? []
  const occupied = rows.reduce((s, r) => s + r.occupied, 0)
  const total = rows.reduce((s, r) => s + r.total_units, 0)
  return (
    <SectionCard
      flush
      title="Occupancy"
      description={rows.length ? `${occupied} of ${total} active units let across ${plural(rows.length, 'property', 'properties')}.` : 'Let and vacant units per active property.'}
      actions={<CsvLink path="/reports/occupancy" />}
    >
      <ReportBody
        query={query}
        cols={5}
        empty={
          <EmptyState
            title="No properties yet"
            description="Add a property and its units to see occupancy."
            action={
              <Button component={Link} to="/properties" variant="default">
                Properties
              </Button>
            }
          />
        }
      >
        {(r) => <DataTable caption="Occupancy" minWidth={560} rows={r} rowKey={(x) => x.property_id} columns={occupancyColumns} />}
      </ReportBody>
    </SectionCard>
  )
}

export function ReportsPage() {
  const [params, setParams] = useSearchParams()
  const requested = params.get('tab') as ReportTab | null
  const tab: ReportTab = requested && TABS.includes(requested) ? requested : 'arrears'
  return (
    <>
      <PageHeader
        title="Reports"
        description="Arrears, collections and occupancy across the company. Each report downloads as CSV with the same columns."
      />
      <Tabs value={tab} onChange={(v) => setParams({ tab: v ?? 'arrears' }, { replace: true })} keepMounted={false}>
        <Tabs.List mb="lg">
          <Tabs.Tab value="arrears">Arrears</Tabs.Tab>
          <Tabs.Tab value="collections">Collections</Tabs.Tab>
          <Tabs.Tab value="occupancy">Occupancy</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="arrears">
          <ArrearsReport />
        </Tabs.Panel>
        <Tabs.Panel value="collections">
          <CollectionsReport />
        </Tabs.Panel>
        <Tabs.Panel value="occupancy">
          <OccupancyReport />
        </Tabs.Panel>
      </Tabs>
    </>
  )
}
